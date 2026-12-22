"""Convertit des PDF (scannés, tableaux, formats variés) en texte propre avec Gemini.

Usage :
    export GEMINI_API_KEY=...            # clé gratuite : https://aistudio.google.com/apikey
    python scripts/convert_pdfs_gemini.py  <dossier_pdf>  <dossier_sortie>

- Chaque page est lue comme une image ; les tableaux deviennent des phrases complètes.
- Les fichiers déjà convertis sont sautés : on peut relancer quand Aabla ajoute des documents.
- Les listes nominatives (admis, résultats) sont IGNORÉES par défaut : données personnelles,
  à valider avec Aabla. Ajouter --include-nominative seulement après validation.
- Sortie : un .md par PDF, avec des marqueurs <!-- page N --> (le numéro de page est conservé).
"""
import argparse
import base64
import io
import json
import os
import sys
import time
import socket
import urllib.error
import urllib.request
from pathlib import Path

MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")  # modifiable si le nom change
NOMINATIVE_HINTS = ("admis", "resultat", "résultat", "liste")

PROMPT = """Tu convertis une page de document universitaire (EMSI, Maroc) en texte propre pour un moteur de recherche.
Règles strictes :
- Recopie fidèlement TOUT le texte en français (ou la langue du document). N'invente rien, ne résume pas.
- Pour chaque TABLEAU : écris une phrase complète par ligne, avec le titre/contexte de la page et les en-têtes
  de colonnes. Si une cellule est fusionnée (jour, classe...), répète sa valeur sur chaque ligne concernée.
- Emploi du temps (jours en lignes, séances en colonnes) : une matière dans une case fusionnée sur PLUSIEURS séances
  doit être écrite pour CHAQUE séance qu'elle couvre (ex. Modèles Statistiques sur les séances 3 et 4 : écris-la aux
  deux séances, ou indique ses horaires de début et de fin). Une case vide = « pas de cours ».
  Exemple : "Planning des examens 4IIR CIR S2 : le mercredi 3 juin 2026, examen de Systèmes distribués de 17h00 à 19h00."
- Recopie exactement les dates, horaires, nombres, noms de salles. Si un chiffre est illisible, écris [illisible].
- Ignore les logos, numéros de page et décorations.
- Ne mets aucun mot de passe ni identifiant secret : écris [MASQUÉ] à la place.
- Réponds uniquement avec le texte, sans commentaire."""


def page_images(pdf: Path, dpi: int = 150):
    """Rend chaque page en JPEG (marche pour les PDF scannés et les gros fichiers)."""
    try:
        import fitz  # PyMuPDF : pip install pymupdf (aucun programme externe requis)

        with fitz.open(str(pdf)) as doc:
            for page in doc:
                yield page.get_pixmap(dpi=dpi).tobytes("jpeg")
        return
    except ImportError:
        pass
    from pdf2image import convert_from_path  # nécessite poppler

    for img in convert_from_path(str(pdf), dpi=dpi):
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=85)
        yield buf.getvalue()


def call_gemini(jpeg: bytes, api_key: str, retries: int = 5) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    body = {
        "contents": [{"parts": [
            {"text": PROMPT},
            {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(jpeg).decode()}},
        ]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": 8192},
    }
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=240) as r:
                data = json.load(r)
            cand = data["candidates"][0]
            text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", [])).strip()
            reason = cand.get("finishReason", "STOP")
            if reason != "STOP":  # réponse coupée : on réessaie, sinon on le signale
                print(f"  ! sortie incomplète ({reason}), essai {attempt + 1}/{retries}", flush=True)
                # RECITATION : le filtre de Google répond pareil à chaque essai, inutile de réessayer
                if reason != "RECITATION" and attempt < retries - 1:
                    time.sleep(3)
                    continue
                return text + f"\n[SORTIE POSSIBLEMENT TRONQUÉE : {reason}]"
            return text
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503) and attempt < retries - 1:
                time.sleep(2 ** attempt * 5)  # quota gratuit : on patiente
                continue
            raise RuntimeError(f"Gemini HTTP {e.code}: {e.read()[:200]!r}") from e
        except (TimeoutError, socket.timeout, urllib.error.URLError, ConnectionError) as e:
            if attempt < retries - 1:  # réseau lent ou coupé : on réessaie
                time.sleep(2 ** attempt * 5)
                continue
            return f"[page non convertie : {type(e).__name__}]"
        except (KeyError, IndexError):
            return "[page non lisible par le modèle]"
    raise RuntimeError("échec après plusieurs essais")


def raw_pdf_text(pdf: Path, page_no: int) -> str:
    """Texte brut du PDF (sans IA) : exact mais sans mise en forme des tableaux."""
    try:
        import fitz

        with fitz.open(str(pdf)) as doc:
            return doc[page_no - 1].get_text().strip()
    except ImportError:
        from pypdf import PdfReader

        return (PdfReader(str(pdf)).pages[page_no - 1].extract_text() or "").strip()


def convert_pdf(pdf: Path, out: Path, api_key: str, pause: float = 4.0, dpi: int = 150) -> int:
    parts = []
    for n, jpeg in enumerate(page_images(pdf, dpi=dpi), start=1):
        text = call_gemini(jpeg, api_key)
        if "TRONQUÉE : RECITATION" in text:
            raw = raw_pdf_text(pdf, n)
            if len(raw) >= 100:
                print(f"  ! page {n} : refus de Gemini (RECITATION) -> texte brut du PDF utilisé", flush=True)
                text = raw
        parts.append(f"<!-- page {n} -->\n{text}")
        time.sleep(pause)  # reste sous la limite du plan gratuit
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"# {pdf.stem}\n\n" + "\n\n".join(parts), encoding="utf-8")
    return len(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"), ap.add_argument("dst")
    ap.add_argument("--include-nominative", action="store_true")
    ap.add_argument("--force", action="store_true", help="reconvertir même si le .md existe")
    ap.add_argument("--only", default="", help="ne traiter que les PDF dont le nom contient ce texte (plusieurs : a|b|c)")
    ap.add_argument("--dpi", type=int, default=150, help="résolution de lecture des pages (250 pour les petits tableaux)")
    a = ap.parse_args()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        sys.exit("Définis GEMINI_API_KEY (clé gratuite sur aistudio.google.com/apikey).")
    src, dst = Path(a.src), Path(a.dst)
    for pdf in sorted(src.rglob("*.pdf")):
        out = dst / pdf.relative_to(src).with_suffix(".md")
        if a.only and not any(k.lower() in pdf.name.lower() for k in a.only.split("|") if k):
            continue
        if out.exists() and not a.force:
            print(f"= déjà converti : {pdf.name}")
        elif not a.include_nominative and any(h in pdf.name.lower() for h in NOMINATIVE_HINTS):
            print(f"! IGNORÉ (liste nominative, à valider avec Aabla) : {pdf.name}")
        else:
            print(f"> {pdf.name} ...", flush=True)
            print(f"  {convert_pdf(pdf, out, key, dpi=a.dpi)} pages -> {out}")


if __name__ == "__main__":
    main()
