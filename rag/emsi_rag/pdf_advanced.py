"""PDF scannés (OCR) et tableaux (un chunk = une ligne autonome).

Idée clé pour les tableaux : un chunk "Vendredi | 14h30 à 16h30" ne veut rien dire seul.
On transforme chaque ligne en phrase complète avec son contexte :
  "[Planning examens 4IIR CIR S2] Jour: Mercredi 03 Juin 2026 ; Matière: Systèmes distribués ; Horaire: 14h30 à 16h30"
"""
import logging
import shutil
from functools import lru_cache
from pathlib import Path

from .ingest import clean, redact_secrets
from .models import Chunk

log = logging.getLogger(__name__)
MIN_TEXT = 40  # en dessous : on considère la page comme une image
_TESS_WIN = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


@lru_cache(maxsize=1)
def ocr_available() -> bool:
    """True si pytesseract, Tesseract (avec 'fra'), pdf2image et Poppler sont utilisables."""
    try:
        import pdf2image  # noqa: F401
        import pytesseract
    except ImportError:
        return False
    if not shutil.which("tesseract") and Path(_TESS_WIN).exists():
        pytesseract.pytesseract.tesseract_cmd = _TESS_WIN
    try:
        langs = pytesseract.get_languages()
    except Exception:  # binaire Tesseract introuvable
        return False
    return "fra" in langs and shutil.which("pdftoppm") is not None


def _ocr_page(pdf_path: str, page_no: int, dpi: int = 300) -> str:
    import pytesseract
    from pdf2image import convert_from_path

    img = convert_from_path(pdf_path, dpi=dpi, first_page=page_no, last_page=page_no)[0]
    img = _remove_grid(img)
    return pytesseract.image_to_string(img, lang="fra+eng", config="--psm 6")


def _remove_grid(img):
    """Efface les traits de tableau (longues lignes sombres) qui perturbent l'OCR."""
    import numpy as np
    from PIL import Image

    a = np.array(img.convert("L"))
    dark = a < 160
    rows = dark.mean(axis=1) > 0.5  # traits horizontaux
    cols = dark.mean(axis=0) > 0.5  # traits verticaux
    a[rows, :] = 255
    a[:, cols] = 255
    # épaisseur des traits : on élargit d'1 px pour ne pas laisser de bavures
    for r in np.where(rows)[0]:
        a[max(r - 1, 0) : r + 2, :] = 255
    for c in np.where(cols)[0]:
        a[:, max(c - 1, 0) : c + 2] = 255
    return Image.fromarray(a)


def _table_to_sentences(table: list[list[str | None]], context: str) -> list[str]:
    rows = [[(c or "").replace("\n", " ").strip() for c in r] for r in table if r]
    rows = [r for r in rows if any(r)]
    if len(rows) < 2:
        return []
    header, body = rows[0], rows[1:]
    out, last = [], [""] * len(header)
    for r in body:
        r = (r + [""] * len(header))[: len(header)]
        # cellules fusionnées : une case vide reprend la valeur de la ligne précédente
        # (uniquement pour la 1re colonne, ex. le jour)
        if not r[0]:
            r[0] = last[0]
        last = r
        cells = [f"{h or 'Col' + str(i + 1)}: {v}" for i, (h, v) in enumerate(zip(header, r)) if v]
        if cells:
            out.append(f"[{context}] " + " ; ".join(cells))
    return out


def _ocr_text_to_table(lines: list[str]) -> list[list[str]]:
    """Reconstruit un tableau depuis des lignes OCR : cellules séparées par '|' ou 2+ espaces.
    Garde les lignes qui ont le même nombre de cellules que l'en-tête (1re ligne à >=3 cellules)."""
    import re

    rows = []
    for l in lines:
        cells = [c.strip() for c in re.split(r"\||\s{2,}", l.strip(" |"))]
        cells = [c for c in cells if c] if "|" not in l else [c.strip() for c in l.strip().strip("|").split("|")]
        rows.append(cells)
    header_i = next((i for i, r in enumerate(rows) if len(r) >= 3), None)
    if header_i is None:
        return []
    n = len(rows[header_i])
    return [rows[header_i]] + [r + [""] * (n - len(r)) for r in rows[header_i + 1 :] if 2 <= len(r) <= n + 1 and any(r)]


def extract_pdf_smart(path: str | Path, category: str | None = None,
                      group_lines: int = 6) -> tuple[list[Chunk], dict]:
    """Retourne (chunks, rapport). Rapport = pages texte / tableau / OCR (pour Aabla)."""
    import pdfplumber

    path = str(path)
    name = Path(path).name
    chunks: list[Chunk] = []
    rep = {"pages": 0, "text": 0, "ocr": 0, "ocr_skipped": 0, "tables": 0, "table_rows": 0}
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            rep["pages"] += 1
            text = page.extract_text() or ""
            ocr = len(text.strip()) < MIN_TEXT
            if ocr:
                if not ocr_available():
                    # OCR indisponible : on ignore cette page au lieu de faire planter l'ingestion
                    log.warning("OCR indisponible : page %d de %s ignorée", i, name)
                    rep["ocr_skipped"] += 1
                    continue
                text = _ocr_page(path, i)
                rep["ocr"] += 1
            else:
                rep["text"] += 1
            text = clean(text)
            # contexte = 1res lignes de la page (titre, classe, semestre...)
            lines = [l for l in text.split("\n") if l.strip()]
            context = " - ".join(l.strip(" |") for l in lines[:3])[:160] or name

            tables = [] if ocr else page.extract_tables()
            if ocr:
                t = _ocr_text_to_table(lines)
                tables = [t] if len(t) >= 3 else []
            if tables:
                for t in tables:
                    rep["tables"] += 1
                    for s in _table_to_sentences(t, context):
                        chunks.append(Chunk(document_name=name, page=i, text=s, category=category))
                        rep["table_rows"] += 1
            else:
                # texte libre ou OCR : groupes de lignes, avec le contexte de la page
                for j in range(0, len(lines), group_lines):
                    block = " | ".join(lines[j : j + group_lines])
                    if len(block) > MIN_TEXT:
                        chunks.append(Chunk(document_name=name, page=i,
                                            text=f"[{context}] {block}" if j else block,
                                            category=category))
    for c in chunks:
        c.text = redact_secrets(c.text)
    return chunks, rep
