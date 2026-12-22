from pathlib import Path

from .embeddings import HashingEmbedder
from .ingest import build_chunks
from .pdf_advanced import extract_pdf_smart
from .llm import ExtractiveLLM
from .models import RagAnswer, Source
from .store import MemoryStore

REFUSAL = (
    "Je n'ai pas trouvé cette information dans les documents de l'EMSI dont je dispose. "
    "Je vous conseille de contacter l'administration."
)


import math
import os
import re
import unicodedata
from collections import Counter

_STOP = set("le la les l de des du d un une et en a au aux pour pendant quel quelle quels quelles est sont que qui quand ou "
            "comment ce cet cette dans sur par avec il elle on y se sa son ses leur leurs mon ma mes ton ta tes".split())


_TIMETABLE = {"emploi", "temps", "horaire", "planning", "calendrier", "seance", "ramadan"}


def _tokens(text: str) -> set[str]:
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    words = [w for w in re.findall(r"[a-z0-9]+", t) if w not in _STOP and len(w) > 1]
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words}  # examens ~ examen


def _q(embedder, texts):
    try:
        return embedder.embed(texts, is_query=True)
    except TypeError:
        return embedder.embed(texts)


class RagService:
    def __init__(self, embedder=None, store=None, llm=None, top_k=4, threshold=0.25, max_sources=3,
                 chunk_size=800, chunk_overlap=120, expand_chars=3000):
        self.embedder = embedder or HashingEmbedder()
        self.store = store or MemoryStore()
        self.llm = llm or ExtractiveLLM()
        self.top_k, self.threshold, self.max_sources = top_k, threshold, max_sources
        self.chunk_size, self.chunk_overlap = chunk_size, chunk_overlap
        self.expand_chars = expand_chars  # complète la page du meilleur résultat (listes, tableaux)

    # --- ingestion -------------------------------------------------------
    def ingest_file(self, path, category=None) -> int:
        """Réindexe un document (remplace l'ancienne version). Retourne le nb de chunks."""
        self.store.delete_document(Path(path).name)
        if Path(path).suffix.lower() == ".pdf":
            chunks, self.last_report = extract_pdf_smart(path, category)  # OCR + tableaux
        else:
            chunks = build_chunks(path, category, self.chunk_size, self.chunk_overlap)
        if chunks:
            self.store.add(chunks, self.embedder.embed([c.text for c in chunks]))
        return len(chunks)

    def ingest_folder(self, folder, exts=(".pdf", ".txt", ".md", ".docx")) -> dict[str, int]:
        root = Path(folder)
        return {
            str(p.relative_to(root)): self.ingest_file(p, category=p.parent.name)
            for p in sorted(root.rglob("*")) if p.suffix.lower() in exts
        }

    # --- question --------------------------------------------------------
    def _idf(self):
        """Poids des mots : un mot rare dans le corpus (« coefficients », « mbds ») compte plus qu'un mot
        présent partout (« modules », « semestre »). Disponible avec le stockage en mémoire."""
        chunks = getattr(self.store, "chunks", None)
        if not chunks:
            return None
        if getattr(self, "_idf_n", -1) != len(chunks):
            df = Counter()
            for c in chunks:
                df.update(_tokens(f"{Path(c.document_name).stem} {c.text}"))
            n = len(chunks)
            self._idf_map = {t: math.log((n + 1) / (k + 1)) + 1 for t, k in df.items()}
            self._idf_default = math.log(n + 1) + 1
            self._idf_n = n
        return self._idf_map

    def _hybrid(self, qt: set[str], qid: set[str], chunk, sem: float) -> float:
        """Sens + mots exacts (pondérés par leur rareté). Le nom du document fait partie du texte
        comparé : « MBDS » ou « Ramadan » ne sont souvent que dans le nom du fichier."""
        idf = self._idf()
        ct = _tokens(f"{Path(chunk.document_name).stem} {chunk.text}")

        def w(t):
            return idf.get(t, self._idf_default) if idf else 1.0

        def frac(words):
            tot = sum(w(t) for t in words)
            return sum(w(t) for t in words & ct) / tot if tot else 0.0

        return sem + 0.5 * frac(qt) + 0.5 * frac(qid)

    def retrieve(self, question: str):
        qvec = _q(self.embedder, [question])[0]
        pool = self.store.search(qvec, max(self.top_k * 8, 400))
        # refus seulement si RIEN n'est proche de la question
        if not pool or pool[0][1] < self.threshold:
            return []
        qt = _tokens(question)
        qid = {t for t in qt if any(ch.isdigit() for ch in t)}
        cands = [(c, s) for c, s in pool if s >= self.threshold - 0.1]
        cands.sort(key=lambda it: self._hybrid(qt, qid, it[0], it[1]), reverse=True)
        best = cands[: self.top_k]
        return best + self._rest_of_page(best, qvec)

    def _rest_of_page(self, hits, qvec):
        """Un tableau ou une liste est coupé en plusieurs morceaux : si le meilleur résultat est dans une page,
        on ajoute les autres morceaux de cette page (les plus proches d'abord, dans une limite de caractères)
        pour que la réponse ne perde pas de lignes (ex. 2 coefficients sur 14 oubliés)."""
        chunks, vecs = getattr(self.store, "chunks", None), getattr(self.store, "vecs", None)
        if not hits or not self.expand_chars or not chunks or vecs is None or not vecs.size:
            return []
        top = hits[0][0]
        taken = {id(c) for c, _ in hits}
        pos = {id(c): i for i, c in enumerate(chunks)}
        # 1) le morceau qui SUIT chacun des 3 meilleurs : une liste commencée dans un morceau continue dans le suivant
        nxt = []
        for c, _ in hits[:3]:
            i = pos.get(id(c))
            if i is not None and i + 1 < len(chunks):
                n = chunks[i + 1]
                if n.document_name == c.document_name and n.page == c.page and id(n) not in taken:
                    taken.add(id(n))
                    nxt.append((i + 1, n, float(vecs[i + 1] @ qvec)))
        # 2) le reste de la page du meilleur résultat, les plus proches d'abord
        extra = [(i, c, float(vecs[i] @ qvec)) for i, c in enumerate(chunks)
                 if c.document_name == top.document_name and c.page == top.page and id(c) not in taken]
        extra.sort(key=lambda t: -t[2])
        kept, used = [], 0
        for i, c, sc in nxt + extra:
            if used + len(c.text) > self.expand_chars:
                continue
            kept.append((i, c, sc))
            used += len(c.text)
        kept.sort(key=lambda t: t[0])  # ordre du document
        return [(c, sc) for _, c, sc in kept]

    def ask(self, question: str) -> RagAnswer:
        hits = self.retrieve(question)
        if not hits:
            return RagAnswer(answer=REFUSAL, sources=[], is_grounded=False, abstained=True)
        # le nom du document est une information (ex. "Emplois_Ramadan") absente du texte du passage
        passages = [f"(Document : {Path(c.document_name).stem}, page {c.page}) {c.text}" for c, _ in hits]
        clarif = ""
        if _tokens(question) & _TIMETABLE:  # demande de précision réservée aux horaires / plannings
            clarif = ("(1) Réponds 'PRECISER : ' suivi d'une courte question UNIQUEMENT si la question ne précise "
                      "pas la classe, la filière ou le groupe alors que les extraits en concernent plusieurs. "
                      "Ne demande jamais autre chose : si un examen normal et un rattrapage existent, donne les deux. ")
        hint = ("\n\n[Consignes : " + clarif + "Réponds avec les extraits. Après ta réponse, termine par une "
                "dernière ligne [SOURCES: numéros des extraits utilisés, ex. 1,3].]")
        answer = self.llm.generate(question + hint, passages)
        if os.environ.get("RAG_DEBUG"):
            print("  [réponse brute du LLM]", answer[:300].replace("\n", " "))
        if answer.strip().upper().startswith("INSUFFISANT"):
            return RagAnswer(answer=REFUSAL, sources=[], is_grounded=False, abstained=True)
        if answer.strip().upper().startswith("PRECISER"):
            # demande de précision : ni réponse sourcée, ni refus (is_grounded=False, abstained=False)
            ask = answer.split(":", 1)[1].strip() if ":" in answer else ""
            return RagAnswer(answer=ask or "Pouvez-vous préciser votre classe ou votre filière ?",
                             sources=[], is_grounded=False, abstained=False)
        # sources = uniquement les extraits cités par le LLM (sinon : tous les extraits trouvés)
        m = re.search(r"\[SOURCES?\s*:\s*([\d,\s]+)\]\s*$", answer.strip(), re.I)
        if m:
            answer = answer.strip()[: m.start()].strip()
            used = [hits[n - 1] for n in sorted({int(x) for x in re.findall(r"\d+", m.group(1))}) if 1 <= n <= len(hits)]
            hits = used or hits
        # retire les mentions « [Extrait 3] » ajoutées par le LLM dans le corps de la réponse
        answer = re.sub(r"\s*[\[(]\s*Extraits?\s*\d+(?:\s*(?:,|et|et\s)\s*\d+)*\s*[\])]", "", answer, flags=re.I).strip()
        # une source par (document, page), dans l'ordre de pertinence, 3 au maximum
        sources, seen = [], set()
        for c, _ in hits:
            key = (c.document_name, c.page)
            if key in seen:
                continue
            seen.add(key)
            sources.append(Source(document_name=c.document_name, page=c.page, excerpt=c.text[:300]))
            if len(sources) == self.max_sources:
                break
        return RagAnswer(answer=answer, sources=sources, is_grounded=True, abstained=False)
