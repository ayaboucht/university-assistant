"""Repère les pages converties qui semblent coupées (texte qui s'arrête en plein mot/phrase).
Usage :  python scripts\\check_converted.py data\\converted
Affiche la commande exacte pour reconvertir seulement les fichiers suspects."""
import re
import sys
from pathlib import Path

END_OK = tuple(".!?:;)]»\"'…") + tuple("0123456789")
folder = Path(sys.argv[1] if len(sys.argv) > 1 else "data/converted")
bad: dict[str, list[str]] = {}
for md in sorted(folder.rglob("*.md")):
    text = md.read_text(encoding="utf-8", errors="ignore")
    if "SORTIE POSSIBLEMENT TRONQUÉE" in text or "page non convertie" in text or "page non lisible" in text:
        bad.setdefault(md.stem, []).append("marqueur d'erreur")
    parts = re.split(r"<!-- page (\d+) -->", text)
    for i in range(1, len(parts) - 1, 2):
        body = parts[i + 1].strip()
        lines = [l.strip() for l in body.splitlines() if l.strip()]
        if not lines:
            bad.setdefault(md.stem, []).append(f"page {parts[i]} vide")
            continue
        last = lines[-1]
        if len(last) > 25 and not last.endswith(END_OK) and re.search(r"[A-Za-zÀ-ÿ]$", last):
            bad.setdefault(md.stem, []).append(f"page {parts[i]} finit en « ...{last[-35:]} »")
if not bad:
    print("Aucune page suspecte.")
    sys.exit()
print(f"{len(bad)} fichier(s) suspect(s) :")
for stem, why in bad.items():
    print(f" - {stem}: {'; '.join(why[:3])}")
names = "|".join(bad)
print("\nPour les reconvertir :")
print(f'python scripts\\convert_pdfs_gemini.py <dossier_pdf> {folder} --include-nominative --force --only "{names}"')
