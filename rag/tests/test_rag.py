from pathlib import Path

from emsi_rag import RagService
from emsi_rag.ingest import build_chunks, sensitive_report, split_text

DATA = Path(__file__).parent.parent / "data"


def _ingest_demo(service):
    """Indexe uniquement les fichiers de démo de data/ (pas les sous-dossiers comme data/converted,
    qui contient le vrai corpus quand on lance les tests depuis le dossier de travail)."""
    for f in sorted(DATA.iterdir()):
        if f.is_file() and f.suffix.lower() in (".pdf", ".txt", ".md", ".docx"):
            service.ingest_file(f, category=DATA.name)


def make():
    s = RagService(threshold=0.3)
    _ingest_demo(s)
    return s


def test_contract_fields():
    r = make().ask("Quelles matières sont évaluées au semestre 2 en 4IIR CIR ?")
    assert set(r.model_dump()) == {"answer", "sources", "is_grounded", "abstained"}
    assert r.is_grounded and not r.abstained
    assert "planning" in r.sources[0].document_name.lower() or r.sources[0].document_name.startswith("demo_")


def test_exam_period():
    r = make().ask("Quand se déroulent les examens du semestre 2 ?")
    assert r.is_grounded
    assert "planning_examens" in r.sources[0].document_name


def test_abstains_out_of_corpus():
    r = make().ask("Quel est le prix de la cantine universitaire ?")
    assert r.abstained and not r.is_grounded and r.sources == []


def test_password_never_indexed():
    s = make()
    assert all("MotDePasseDemo" not in c.text for c in s.store.chunks)
    r = s.ask("Quel est le mot de passe de la plateforme CrossKnowledge ?")
    assert "MotDePasseDemo" not in r.answer
    assert all("MotDePasseDemo" not in x.excerpt for x in r.sources)


def test_sensitive_report():
    assert sensitive_report("mot de passe : abc contact a@b.ma")["secrets"] == 1


def test_chunk_overlap_and_size():
    text = "\n\n".join(f"Paragraphe {i}. " + "mot " * 60 for i in range(10))
    parts = split_text(text, size=300, overlap=50)
    assert len(parts) > 3 and all(len(p) <= 300 + 55 for p in parts)


def test_reingest_replaces():
    s = make()
    n = len(s.store.chunks)
    s.ingest_file(DATA / "planning_examens_extrait.txt")
    assert len(s.store.chunks) == n


def test_table_pdf_rows_are_self_contained():
    from emsi_rag.pdf_advanced import extract_pdf_smart
    ch, rep = extract_pdf_smart(DATA / "demo_table.pdf")
    assert rep["tables"] == 1 and rep["table_rows"] == 5
    row = next(c.text for c in ch if "Systèmes distribués" in c.text)
    assert "Mercredi 03 Juin 2026" in row and "17h00" in row  # jour hérité de la cellule fusionnée


def test_scanned_pdf_is_ocrd_and_rebuilt():
    from emsi_rag.pdf_advanced import extract_pdf_smart
    ch, rep = extract_pdf_smart(DATA / "demo_scan.pdf")
    if rep.get("ocr_indisponible"):
        import pytest
        pytest.skip("OCR (pytesseract/Tesseract/poppler) non installé sur cette machine")
    assert rep["ocr"] == 1 and rep["table_rows"] == 5
    row = next(c.text for c in ch if "Gestion de Projet" in c.text)
    assert "Vendredi 05 Juin 2026" in row


def test_question_on_table_finds_right_row():
    s = make()
    r = s.ask("Quand est l'examen de Systèmes distribués ?")
    assert r.is_grounded and "Mercredi 03 Juin 2026" in r.sources[0].excerpt


def test_markdown_with_page_markers_keeps_page_numbers(tmp_path):
    f = tmp_path / "plan.md"
    f.write_text("# plan\n\n<!-- page 1 -->\nLe mercredi 3 juin 2026, examen de Systèmes distribués de 17h00 à 19h00.\n\n"
                 "<!-- page 2 -->\nLe vendredi 5 juin 2026, examen de Gestion de Projet de 11h00 à 12h30.", encoding="utf-8")
    from emsi_rag.ingest import build_chunks
    pages = sorted({c.page for c in build_chunks(f)})
    assert pages == [1, 2]


def test_gemini_script_skips_nominative_and_existing(tmp_path, monkeypatch, capsys):
    import importlib.util, sys
    spec = importlib.util.spec_from_file_location("conv", DATA.parent / "scripts" / "convert_pdfs_gemini.py")
    conv = importlib.util.module_from_spec(spec); spec.loader.exec_module(conv)
    src, dst = tmp_path / "in", tmp_path / "out"; src.mkdir()
    (src / "Liste des admis.pdf").write_bytes((DATA / "demo_table.pdf").read_bytes())
    (src / "planning.pdf").write_bytes((DATA / "demo_table.pdf").read_bytes())
    monkeypatch.setattr(conv, "call_gemini", lambda jpeg, key, retries=5: "texte propre")
    monkeypatch.setattr(conv.time, "sleep", lambda s: None)
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setattr(sys, "argv", ["x", str(src), str(dst)])
    conv.main()
    assert (dst / "planning.md").exists() and not (dst / "Liste des admis.md").exists()
    assert "<!-- page 1 -->" in (dst / "planning.md").read_text()


def test_gemini_retries_on_timeout_instead_of_crashing(monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("conv2", DATA.parent / "scripts" / "convert_pdfs_gemini.py")
    conv = importlib.util.module_from_spec(spec); spec.loader.exec_module(conv)
    calls = {"n": 0}

    def boom(req, timeout):
        calls["n"] += 1
        raise TimeoutError("The read operation timed out")

    monkeypatch.setattr(conv.urllib.request, "urlopen", boom)
    monkeypatch.setattr(conv.time, "sleep", lambda s: None)
    out = conv.call_gemini(b"x", "k", retries=3)
    assert calls["n"] == 3 and "non convertie" in out


def test_gemini_truncated_output_is_flagged(monkeypatch):
    import importlib.util, io, json
    spec = importlib.util.spec_from_file_location("conv3", DATA.parent / "scripts" / "convert_pdfs_gemini.py")
    conv = importlib.util.module_from_spec(spec); spec.loader.exec_module(conv)
    body = json.dumps({"candidates": [{"finishReason": "MAX_TOKENS",
                                       "content": {"parts": [{"text": "Nota-Bene : chaque étudiant doit se mun"}]}}]}).encode()

    class R(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): pass

    monkeypatch.setattr(conv.urllib.request, "urlopen", lambda req, timeout: R(body))
    monkeypatch.setattr(conv.time, "sleep", lambda s: None)
    out = conv.call_gemini(b"x", "k", retries=2)
    assert "TRONQUÉE" in out and "se mun" in out


def test_recitation_is_not_retried_and_falls_back_to_raw_text(tmp_path, monkeypatch):
    import importlib.util, io, json
    spec = importlib.util.spec_from_file_location("conv4", DATA.parent / "scripts" / "convert_pdfs_gemini.py")
    conv = importlib.util.module_from_spec(spec); spec.loader.exec_module(conv)
    body = json.dumps({"candidates": [{"finishReason": "RECITATION",
                                       "content": {"parts": [{"text": "début"}]}}]}).encode()
    calls = {"n": 0}

    class R(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): pass

    def fake(req, timeout):
        calls["n"] += 1
        return R(body)

    monkeypatch.setattr(conv.urllib.request, "urlopen", fake)
    monkeypatch.setattr(conv.time, "sleep", lambda s: None)
    out = tmp_path / "o.md"
    conv.convert_pdf(DATA / "demo_table.pdf", out, "k", pause=0)
    txt = out.read_text(encoding="utf-8")
    assert calls["n"] == 1                      # pas de 5 essais inutiles
    assert "PLANNING DES EXAMENS" in txt and "TRONQUÉE" not in txt   # texte brut du PDF


def test_hybrid_picks_exact_class_when_embeddings_tie():
    import numpy as np
    from emsi_rag.models import Chunk

    class Const:  # embeddings identiques : seul le lexical peut départager
        dim = 3
        def embed(self, texts, is_query=False):
            return np.tile(np.array([[1.0, 0, 0]], dtype="float32"), (len(texts), 1))

    s = RagService(embedder=Const(), threshold=0.1, top_k=2)
    texts = [f"Emploi du temps (3IIR G{g}) Mois de Ramadan : le jour de Lundi, Séance 1, matière M{g}" for g in range(2, 12)]
    texts.append("Emploi du temps (3IIR G1) Mois de Ramadan : le jour de Lundi, Séance 1, matière SQL SERVER")
    chunks = [Chunk(document_name="r.md", page=1, text=t) for t in texts]
    s.store.add(chunks, s.embedder.embed(texts))
    hits = s.retrieve("Quel est l'emploi du temps du lundi pendant le ramadan en 3IIR G1 ?")
    assert "SQL SERVER" in hits[0][0].text


def test_hybrid_finds_exact_class_among_hundreds_of_lookalikes():
    import numpy as np
    from emsi_rag.models import Chunk

    class Const:
        dim = 3
        def embed(self, texts, is_query=False):
            return np.tile(np.array([[1.0, 0, 0]], dtype="float32"), (len(texts), 1))

    s = RagService(embedder=Const(), threshold=0.1, top_k=5)
    texts = [f"Emploi du temps (3IIR G{g}) Mois de Ramadan : le jour de Lundi, matière M{g}" for g in range(2, 300)]
    texts.append("Emploi du temps (3IIR G1) Mois de Ramadan : le jour de Lundi, matière SQL SERVER")
    s.store.add([Chunk(document_name="r.md", page=1, text=t) for t in texts], s.embedder.embed(texts))
    assert "SQL SERVER" in s.retrieve("emploi du temps du lundi ramadan 3IIR G1")[0][0].text


def test_exact_class_beats_slightly_higher_semantic_lookalikes():
    import numpy as np
    from emsi_rag.models import Chunk
    from emsi_rag.store import MemoryStore

    class Q:
        dim = 3
        def embed(self, texts, is_query=False):
            return np.array([[1.0, 0.0, 0.0]], dtype="float32")

    def vec(cos):
        return np.array([cos, (1 - cos * cos) ** 0.5, 0.0], dtype="float32")

    s = RagService(embedder=Q(), threshold=0.80, top_k=3)
    texts = [f"Emploi du temps (3IIR G{g}) Mois de Ramadan : le jour de Lundi" for g in range(2, 12)]
    texts += [f"Emploi du temps (2DSI G{g}) Mois de Ramadan : le jour de Lundi" for g in range(1, 5)]
    vecs = [vec(0.89)] * len(texts)
    texts.append("Emploi du temps (3IIR G1) Mois de Ramadan : le jour de Lundi, matière SQL SERVER")
    vecs.append(vec(0.84))  # le bon passage est un peu MOINS proche sémantiquement
    s.store = MemoryStore()
    s.store.add([Chunk(document_name="r.md", page=1, text=t) for t in texts], np.array(vecs))
    hits = s.retrieve("Quel est l'emploi du temps du lundi pendant le ramadan en 3IIR G1 ?")
    assert "SQL SERVER" in hits[0][0].text


def test_abstains_when_nothing_is_close():
    import numpy as np
    from emsi_rag.models import Chunk
    from emsi_rag.store import MemoryStore

    class Q:
        dim = 3
        def embed(self, texts, is_query=False):
            return np.array([[1.0, 0.0, 0.0]], dtype="float32")

    s = RagService(embedder=Q(), threshold=0.80)
    s.store = MemoryStore()
    s.store.add([Chunk(document_name="r.md", page=1, text="Autre sujet")], np.array([[0.5, 0.86, 0.0]], dtype="float32"))
    assert s.ask("Quel est le prix de la cantine ?").abstained


def test_sources_are_grouped_by_document_and_page():
    import numpy as np
    from emsi_rag.models import Chunk
    from emsi_rag.store import MemoryStore

    class Q:
        dim = 2
        def embed(self, texts, is_query=False):
            return np.array([[1.0, 0.0]], dtype="float32")

    s = RagService(embedder=Q(), threshold=0.5, top_k=10)
    chunks = [Chunk(document_name="r.md", page=1, text=f"Emploi lundi séance {i}") for i in range(8)]
    chunks += [Chunk(document_name="a.md", page=2, text="Emploi lundi autre"), Chunk(document_name="a.md", page=3, text="Emploi lundi p3"),
               Chunk(document_name="b.md", page=1, text="Emploi lundi b")]
    s.store = MemoryStore()
    s.store.add(chunks, np.tile(np.array([[1.0, 0.0]], dtype="float32"), (len(chunks), 1)))
    r = s.ask("Emploi lundi")
    keys = [(x.document_name, x.page) for x in r.sources]
    assert len(keys) == len(set(keys)) and len(keys) <= 3


def test_vague_question_gets_a_clarifying_question_not_a_refusal():
    class Clarify:
        def generate(self, question, passages):
            assert "PRECISER" in question  # la consigne est bien transmise au LLM
            return "PRECISER : Pour quelle classe souhaitez-vous l'emploi du temps ?"

    s = RagService(llm=Clarify(), threshold=0.3)
    _ingest_demo(s)
    r = s.ask("Quel est le planning des matières évaluées au semestre 2 ?")
    assert r.answer.startswith("Pour quelle classe") and not r.abstained and not r.is_grounded and r.sources == []


def test_sources_limited_to_extracts_cited_by_llm():
    import numpy as np
    from emsi_rag.models import Chunk
    from emsi_rag.store import MemoryStore

    class Q:
        dim = 2
        def embed(self, texts, is_query=False):
            return np.array([[1.0, 0.0]], dtype="float32")

    class Cite2:
        def generate(self, question, passages):
            return "Le lundi 8 juin.\n[SOURCES: 2]"

    s = RagService(embedder=Q(), llm=Cite2(), threshold=0.5, top_k=3)
    docs = ["a.md", "b.md", "c.md"]
    s.store = MemoryStore()
    s.store.add([Chunk(document_name=d, page=1, text=f"Planning examen lundi {d}") for d in docs],
                np.tile(np.array([[1.0, 0.0]], dtype="float32"), (3, 1)))
    r = s.ask("Planning examen lundi")
    assert r.answer == "Le lundi 8 juin." and len(r.sources) == 1
    assert r.sources[0].document_name in docs


def test_rare_word_and_document_name_beat_generic_results():
    import numpy as np
    from emsi_rag.models import Chunk
    from emsi_rag.store import MemoryStore

    class Q:
        dim = 2
        def embed(self, texts, is_query=False):
            return np.array([[1.0, 0.0]], dtype="float32")

    def vec(c):
        return np.array([c, (1 - c * c) ** 0.5], dtype="float32")

    s = RagService(embedder=Q(), threshold=0.8, top_k=3)
    chunks, vecs = [], []
    for i in range(60):  # résultats d'étudiants : mots génériques, un peu plus proches en sens
        chunks.append(Chunk(document_name="4IIR_Résultats_du_premier_semestre.md", page=1,
                            text=f"Pour le niveau 4IIR, Résultats du Premier Semestre, l'étudiant E{i} a pour les modules A et B"))
        vecs.append(vec(0.90))
    chunks.append(Chunk(document_name="Coefficients_4IIR-s1.md", page=1, text="Module MS7IIR04 Base de données avancée : 3,5"))
    vecs.append(vec(0.86))
    s.store = MemoryStore(); s.store.add(chunks, np.array(vecs))
    hits = s.retrieve("Quels sont les coefficients des modules en 4IIR au semestre 1 ?")
    assert hits[0][0].document_name == "Coefficients_4IIR-s1.md"


def test_program_chunk_found_through_document_name_only():
    import numpy as np
    from emsi_rag.models import Chunk
    from emsi_rag.store import MemoryStore

    class Q:
        dim = 2
        def embed(self, texts, is_query=False):
            return np.array([[1.0, 0.0]], dtype="float32")

    def vec(c):
        return np.array([c, (1 - c * c) ** 0.5], dtype="float32")

    s = RagService(embedder=Q(), threshold=0.8, top_k=2)
    chunks = [Chunk(document_name="Plaquette-IA2.md", page=1, text="LE PROGRAMME EN BREF : cours de Machine Learning") for _ in range(30)]
    chunks.append(Chunk(document_name="Plaquette-MBDS-EMSI-2026-2027.md", page=2, text="LE PROGRAMME EN BREF : UE 1 Big Data (6 ECTS)"))
    s.store = MemoryStore()
    s.store.add(chunks, np.array([vec(0.88)] * 30 + [vec(0.86)]))
    assert s.retrieve("Quel est le programme de la formation MBDS ?")[0][0].document_name.startswith("Plaquette-MBDS")


def test_inline_extract_mentions_are_removed_from_answer():
    class Chatty:
        def generate(self, question, passages):
            return "Lundi 8 juin [Extrait 8]. Rattrapage le 1er juillet (Extrait 1, 3).\n[SOURCES: 1]"

    s = RagService(llm=Chatty(), threshold=0.3)
    _ingest_demo(s)
    r = s.ask("Quelles sont les matières évaluées au semestre 2 des examens ?")
    assert "Extrait" not in r.answer and r.answer.startswith("Lundi 8 juin")


def test_plural_matches_singular_in_hybrid_tokens():
    from emsi_rag.service import _tokens
    assert _tokens("les examens") == _tokens("un examen")
    assert "3iir" in _tokens("3IIR G1") and "g1" in _tokens("3IIR G1")


def test_clarification_instruction_only_for_timetable_questions():
    seen = {}

    class Spy:
        def generate(self, question, passages):
            seen["q"] = question
            return "Réponse.\n[SOURCES: 1]"

    s = RagService(llm=Spy(), threshold=0.3)
    _ingest_demo(s)
    s.ask("Quels ateliers sont organisés au semestre 2 des examens ?")
    assert "PRECISER" not in seen["q"] and "SOURCES" in seen["q"]
    s.ask("Quel est le planning des examens du semestre 2 ?")
    assert "PRECISER" in seen["q"]


def test_missing_ocr_does_not_crash_ingestion(monkeypatch):
    import emsi_rag.pdf_advanced as pa
    monkeypatch.setattr(pa, "_ocr_page", lambda *a, **k: None)
    ch, rep = pa.extract_pdf_smart(DATA / "demo_scan.pdf")
    assert rep["ocr_indisponible"] == 1 and ch == []


def test_rest_of_the_best_page_is_given_to_the_llm_so_lists_are_complete(tmp_path):
    """Un tableau découpé en plusieurs morceaux : les lignes éloignées de la question ne doivent pas être perdues."""
    lignes = [f"Matière numéro {i} du semestre : coefficient {i},5" for i in range(1, 13)]
    f = tmp_path / "Coefficients_test.md"
    f.write_text("<!-- page 1 -->\n" + "\n".join(lignes), encoding="utf-8")
    vues = []

    class Capture:
        def generate(self, question, passages):
            vues.extend(passages)
            return "ok [SOURCES: 1]"

    s = RagService(top_k=2, llm=Capture(), chunk_size=60, chunk_overlap=0, threshold=-1)
    s.ingest_file(f)
    s.ask("Quels sont les coefficients ?")
    texte = " ".join(vues)
    assert all(f"numéro {i} " in texte for i in range(1, 13))
    # et sans l'option, seuls les meilleurs morceaux sont transmis
    vues.clear()
    s2 = RagService(top_k=2, llm=Capture(), chunk_size=60, chunk_overlap=0, threshold=-1, expand_chars=0)
    s2.ingest_file(f)
    s2.ask("Quels sont les coefficients ?")
    assert len(vues) == 2


def test_chunk_following_a_top_hit_is_added_even_on_another_page_budget(tmp_path):
    """Une liste commencée dans un morceau et finie dans le suivant (ex. cours IA2) ne doit pas être coupée."""
    f = tmp_path / "Plaquette_test.md"
    debut = "Le programme regroupe les cours suivants : Machine Learning, Vision, TALN."
    suite = "Systèmes réactifs, Algorithmes évolutionnaires, Optimisation combinatoire."
    remplissage = [f"Paragraphe sans rapport numéro {i} sur la vie du campus et les clubs." for i in range(30)]
    f.write_text("<!-- page 1 -->\n" + debut + "\n" + suite + "\n" + "\n".join(remplissage), encoding="utf-8")
    vues = []

    class Capture:
        def generate(self, question, passages):
            vues.extend(passages)
            return "ok [SOURCES: 1]"

    s = RagService(top_k=1, llm=Capture(), chunk_size=80, chunk_overlap=0, threshold=-1, expand_chars=200)
    s.ingest_file(f)
    s.ask("Quel est le programme ? cours suivants Machine Learning Vision TALN")
    assert any("Algorithmes évolutionnaires" in p for p in vues)


def test_every_chunk_of_a_timetable_page_carries_its_class(tmp_path):
    """Les lignes d'un emploi du temps (« Le mardi, Séance 1... ») doivent rester rattachées à leur classe."""
    f = tmp_path / "Emplois_test.md"
    lignes = [f"- Le mardi, Séance {i} ({i}h00 à {i}h30) : Matière numéro {i}, Salle {i}." for i in range(1, 9)]
    f.write_text("<!-- page 1 -->\nClasse : 3ème Année (3IIR G1)\nMois de Ramadan\n" + "\n".join(lignes), encoding="utf-8")
    chunks = build_chunks(f, size=120, overlap=0)
    assert len(chunks) > 2
    assert all("3IIR G1" in c.text for c in chunks)
