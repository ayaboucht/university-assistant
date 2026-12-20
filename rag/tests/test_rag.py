from pathlib import Path

import pytest

from emsi_rag import RagService
from emsi_rag.ingest import build_chunks, sensitive_report, split_text

DATA = Path(__file__).parent.parent / "data"

from emsi_rag.pdf_advanced import ocr_available

needs_ocr = pytest.mark.skipif(not ocr_available(), reason="OCR indisponible (Tesseract / pytesseract / poppler)")


def make():
    s = RagService(threshold=0.3)
    # uniquement les fichiers de démo (pas data/converted, qui contient les vrais documents)
    for p in sorted(DATA.iterdir()):
        if p.is_file() and p.suffix.lower() in (".pdf", ".txt", ".md", ".docx"):
            s.ingest_file(p, category=p.parent.name)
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


@needs_ocr
def test_scanned_pdf_is_ocrd_and_rebuilt():
    from emsi_rag.pdf_advanced import extract_pdf_smart
    ch, rep = extract_pdf_smart(DATA / "demo_scan.pdf")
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
