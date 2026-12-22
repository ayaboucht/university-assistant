"""Extraction (PDF/TXT/DOCX), nettoyage, détection de contenu sensible, chunking."""
import re
import unicodedata
from pathlib import Path

from .models import Chunk

# Documents / passages à ne pas indexer (checklist : données personnelles, secrets).
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?:\+212|0)[\s.]?[5-7](?:[\s.]?\d{2}){4}")
_CIN = re.compile(r"\b[A-Z]{1,2}\d{5,6}\b")
_SECRET = re.compile(r"(mot de passe|password|mdp)\s*:\s*\S+", re.I)


def extract_pages(path: str | Path) -> list[tuple[int | None, str]]:
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".pdf":
        try:
            import fitz  # PyMuPDF

            with fitz.open(p) as doc:
                return [(i + 1, pg.get_text()) for i, pg in enumerate(doc)]
        except ImportError:
            from pypdf import PdfReader

            return [(i + 1, pg.extract_text() or "") for i, pg in enumerate(PdfReader(p).pages)]
    if ext == ".docx":
        import docx

        return [(None, "\n".join(par.text for par in docx.Document(p).paragraphs))]
    raw = p.read_text(encoding="utf-8", errors="ignore")
    # fichiers produits par scripts/convert_pdfs_gemini.py : marqueurs <!-- page N -->
    marks = re.split(r"<!-- page (\d+) -->", raw)
    if len(marks) > 1:
        return [(int(marks[i]), marks[i + 1]) for i in range(1, len(marks) - 1, 2)]
    return [(None, raw)]


def clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("­", "").replace("\xa0", " ")
    text = re.sub(r"-\n(?=[a-zà-ÿ])", "", text)  # mots coupés en fin de ligne
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def sensitive_report(text: str) -> dict[str, int]:
    """Compte les indices de données personnelles / secrets (pour Aabla)."""
    return {
        "emails": len(_EMAIL.findall(text)),
        "phones": len(_PHONE.findall(text)),
        "cin": len(_CIN.findall(text)),
        "secrets": len(_SECRET.findall(text)),
    }


def redact_secrets(text: str) -> str:
    return _SECRET.sub(r"\1 : [MASQUÉ]", text)


def split_text(text: str, size: int = 800, overlap: int = 120) -> list[str]:
    """Découpage récursif (paragraphes -> lignes -> phrases -> mots) avec chevauchement."""
    seps = ["\n\n", "\n", ". ", " "]

    def rec(t: str, level: int) -> list[str]:
        if len(t) <= size:
            return [t]
        if level >= len(seps):
            return [t[i : i + size] for i in range(0, len(t), size)]
        parts, out, cur = t.split(seps[level]), [], ""
        for part in parts:
            cand = f"{cur}{seps[level]}{part}" if cur else part
            if len(cand) <= size:
                cur = cand
            else:
                if cur:
                    out.append(cur)
                if len(part) > size:
                    out.extend(rec(part, level + 1))
                    cur = ""
                else:
                    cur = part
        if cur:
            out.append(cur)
        return out

    base = [c.strip() for c in rec(text, 0) if c.strip()]
    if overlap <= 0:
        return base
    res = [base[0]] if base else []
    for prev, c in zip(base, base[1:]):
        res.append(prev[-overlap:].lstrip() + " " + c)
    return res


def build_chunks(
    path: str | Path,
    category: str | None = None,
    size: int = 800,
    overlap: int = 120,
    mask_secrets: bool = True,
) -> list[Chunk]:
    name = Path(path).name
    chunks: list[Chunk] = []
    for page, raw in extract_pages(path):
        text = clean(raw)
        if mask_secrets:
            text = redact_secrets(text)
        # En-tête de contexte : sur un emploi du temps, les lignes d'un même tableau (« Le mardi, Séance 1... »)
        # ne disent pas de quelle classe il s'agit ; la ligne « Classe : ... » n'est que dans le 1er morceau.
        m = re.search(r"(?im)^\s*classe\s*:\s*(.{5,140}?)\s*$", text)
        ctx = f"[Classe : {m.group(1)}] " if m else ""
        for piece in split_text(text, size, overlap):
            if len(piece) >= 30:
                if ctx and m.group(1)[:40] not in piece:
                    piece = ctx + piece
                chunks.append(Chunk(document_name=name, page=page, text=piece, category=category))
    return chunks
