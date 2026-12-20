"""Tests de cohérence du référentiel documentaire (corpus_index.csv)."""

import csv
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
CORPUS_INDEX_PATH = ROOT_DIR / "data" / "reference" / "corpus_index.csv"
ORIGINAL_FILES_DIR = ROOT_DIR / "data" / "raw" / "original_files"

REQUIRED_COLUMNS = {
    "doc_id",
    "nom_fichier",
    "chemin_relatif",
    "categorie",
    "statut",
    "extractible",
    "sha256",
}


def test_corpus_index_has_required_columns_and_unique_ids() -> None:
    """Vérifie la structure et l’unicité des identifiants dans corpus_index.csv."""
    assert CORPUS_INDEX_PATH.exists(), "Le fichier corpus_index.csv est introuvable."

    with CORPUS_INDEX_PATH.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames is not None
        assert REQUIRED_COLUMNS.issubset(set(reader.fieldnames))
        rows = list(reader)

    assert len(rows) > 0, "Le corpus indexé ne doit pas être vide."

    doc_ids = [row["doc_id"] for row in rows]
    assert len(doc_ids) == len(set(doc_ids)), "Doublons détectés sur doc_id."


def test_corpus_index_files_exist_on_disk() -> None:
    """Vérifie que chaque document recensé existe dans data/raw/original_files."""
    with CORPUS_INDEX_PATH.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    missing = [
        row["chemin_relatif"]
        for row in rows
        if row["chemin_relatif"]
        and not (ORIGINAL_FILES_DIR / row["chemin_relatif"]).exists()
    ]
    assert missing == [], f"Fichiers manquants sur disque : {missing}"
