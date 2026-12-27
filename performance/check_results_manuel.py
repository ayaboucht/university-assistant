"""Vérifie les résultats CSV de JMeter selon les seuils du TP."""

import argparse
import csv
import math
from collections import Counter
from pathlib import Path

USERS = 20
QUESTIONS_PER_USER = 10
RAG_LABEL = "04 - Question Assistant RAG"
MAX_P95_MS = 500
MAX_ERROR_RATE = 0.01
PERCENTILE = 0.95


def check_metrics(name: str, samples: list[tuple[int, bool]]) -> bool:
    """Calcule le P95 par rang et le taux d’erreur sur un groupe de requêtes."""
    durations = sorted(elapsed for elapsed, _ in samples)
    count = len(durations)
    if not count:
        print(f"{name} | Aucune mesure reçue.")
        return False
    p95 = durations[math.ceil(PERCENTILE * count) - 1]
    error_rate = sum(not success for _, success in samples) / count
    print(
        f"{name} | {count} requêtes | Moyenne {sum(durations) / count:.0f} ms | "
        f"P95 {p95} ms | Erreurs {error_rate:.2%}"
    )
    return p95 <= MAX_P95_MS and error_rate <= MAX_ERROR_RATE


def validate(
    path: Path, *, users: int = USERS, questions_per_user: int = QUESTIONS_PER_USER
) -> None:
    """Contrôle le volume et les seuils du scénario, y compris en cas d’arrêt anticipé."""
    expected_counts = {
      "01 - Verification Health API": users,
      "02 - Authentification JWT": users,
      "03 - Creation Conversation": users,
      RAG_LABEL: users * questions_per_user,
    }
    samples: list[tuple[int, bool]] = []
    questions: list[tuple[int, bool]] = []
    events: list[tuple[int, int]] = []
    counts: Counter[str] = Counter()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"elapsed", "success", "label"}.issubset(reader.fieldnames or []):
            raise ValueError("Le fichier JTL doit contenir elapsed, success et label.")
        for row in reader:
            label = row["label"]
            if None in row.values():
                raise ValueError(
                    f"Enregistrement incomplet à la ligne {reader.line_num}."
                )
            elapsed = int(row["elapsed"])
            success = row["success"].lower()
            if elapsed < 0 or success not in {"true", "false"}:
                raise ValueError(f"Mesure invalide à la ligne {reader.line_num}.")
            sample = (elapsed, success == "true")
            samples.append(sample)
            counts[label] += 1
            if label == RAG_LABEL:
                questions.append(sample)
                if "timeStamp" in row and elapsed:
                    start = int(row["timeStamp"])
                    events.extend([(start, 1), (start + elapsed, -1)])

    print(f"Seuils du TP | P95 <= {MAX_P95_MS} ms | Erreurs <= {MAX_ERROR_RATE:.0%}")
    overall_ok = check_metrics("Total", samples)
    rag_ok = check_metrics("Questions RAG", questions)
    if events:
        active = peak = 0
        for _, change in sorted(events):
            active += change
            peak = max(peak, active)
        print(f"Pic de requêtes chat simultanées | {peak}")
    if counts != expected_counts:
        expected = sum(expected_counts.values())
        raise ValueError(
            f"Scénario incomplet ou différent du TP. {len(samples)} requêtes et "
            f"{len(questions)} questions reçues, {expected} requêtes et "
            f"{expected_counts[RAG_LABEL]} questions attendues."
        )
    if not (overall_ok and rag_ok):
        raise ValueError("Au moins un seuil du TP est dépassé.")
    print("VALIDÉ | Scénario complet et seuils respectés.")


def main() -> None:
    """Accepte le fichier du TP par défaut ou un chemin fourni en argument."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path, default=Path("results.jtl"))
    parser.add_argument("--users", type=int, default=USERS)
    parser.add_argument("--loops", type=int, default=QUESTIONS_PER_USER)
    args = parser.parse_args()
    try:
        validate(args.file, users=args.users, questions_per_user=args.loops)
    except (OSError, ValueError, csv.Error) as error:
        raise SystemExit(f"ÉCHEC | {error}") from error


if __name__ == "__main__":
    main()
