"""Extraction des noms et adresses académiques depuis un fichier Excel ou CSV."""

from __future__ import annotations

import csv
import io
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

EMAIL_HEADERS = {
    "email",
    "e-mail",
    "mail",
    "courriel",
    "adresse",
    "adresse academique",
    "email academique",
    "mail academique",
}
FIRST_NAME_HEADERS = {"prenom", "first name", "firstname", "given name"}
LAST_NAME_HEADERS = {"nom", "last name", "lastname", "surname", "family name"}
FULL_NAME_HEADERS = {
    "nom complet",
    "full name",
    "fullname",
    "name",
    "etudiant",
    "nom et prenom",
    "prenom et nom",
}


@dataclass(frozen=True)
class StudentImportRow:
    """Ligne extraite contenant le numéro de ligne, le nom et l’adresse."""

    row_number: int
    name: str | None
    email: str


def _normalize_header(value: object) -> str:
    """Normalise un en-tête de colonne sans accents ni casse."""
    raw = str(value or "").strip().lower()
    decomposed = unicodedata.normalize("NFKD", raw)
    cleaned = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(cleaned.replace("_", " ").replace("-", " ").split())


def _find_column(headers: list[str], candidates: set[str]) -> int | None:
    """Retourne l’index de la première colonne correspondant aux candidats."""
    for idx, header in enumerate(headers):
        if header in candidates:
            return idx
    for idx, header in enumerate(headers):
        if any(candidate in header for candidate in candidates):
            return idx
    return None


def _read_tabular_rows(filename: str, content: bytes) -> list[list[str]]:
    """Lit les lignes d’un fichier .xlsx ou .csv en mémoire."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".csv":
        text = content.decode("utf-8-sig", errors="replace")
        return [[cell.strip() for cell in row] for row in csv.reader(io.StringIO(text))]
    if suffix in {".xlsx", ".xlsm"}:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            sheet = workbook.active
            if sheet is None:
                return []
            return [
                [str(cell).strip() if cell is not None else "" for cell in row]
                for row in sheet.iter_rows(values_only=True)
            ]
        finally:
            workbook.close()
    raise ValueError("Format non supporté. Importez un fichier Excel (.xlsx) ou CSV.")


def parse_students_file(filename: str, content: bytes) -> list[StudentImportRow]:
    """Extrait les étudiants (nom + e-mail) en ignorant les colonnes annexes."""
    raw_rows = [row for row in _read_tabular_rows(filename, content) if any(row)]
    if not raw_rows:
        return []

    headers = [_normalize_header(cell) for cell in raw_rows[0]]
    email_idx = _find_column(headers, EMAIL_HEADERS)
    full_name_idx = _find_column(headers, FULL_NAME_HEADERS)
    first_name_idx = _find_column(headers, FIRST_NAME_HEADERS)
    last_name_idx = _find_column(headers, LAST_NAME_HEADERS)

    has_header = email_idx is not None
    start_row = 1 if has_header else 0

    if email_idx is None:
        # Repli : détecte automatiquement la colonne contenant des @
        for col in range(len(raw_rows[0])):
            if any("@" in row[col] for row in raw_rows if col < len(row)):
                email_idx = col
                break

    if email_idx is None:
        raise ValueError(
            "Aucune colonne contenant des adresses e-mail n’a été trouvée."
        )

    results: list[StudentImportRow] = []
    for offset, row in enumerate(raw_rows[start_row:], start=start_row + 1):
        email = row[email_idx].strip() if email_idx < len(row) else ""
        if not email:
            continue

        parts: list[str] = []
        if (
            first_name_idx is not None
            and first_name_idx < len(row)
            and row[first_name_idx]
        ):
            parts.append(row[first_name_idx])
        if (
            last_name_idx is not None
            and last_name_idx < len(row)
            and row[last_name_idx]
        ):
            parts.append(row[last_name_idx])

        if parts:
            name: str | None = " ".join(parts)
        elif full_name_idx is not None and full_name_idx < len(row):
            name = row[full_name_idx] or None
        else:
            name = None

        results.append(StudentImportRow(row_number=offset, name=name, email=email))
    return results
