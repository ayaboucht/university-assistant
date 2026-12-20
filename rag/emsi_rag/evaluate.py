"""Évaluation : hit rate@k, MRR, taux de refus correct. Usage :
python -m emsi_rag.evaluate data/ tests/qa_dataset.csv
CSV : question, expected_document, type (couverte | sans_reponse)"""
import csv
import sys

from .service import RagService


def evaluate(service: RagService, qa_csv: str, k: int = 4) -> dict:
    hits = rr = covered = refus_ok = unanswerable = 0
    with open(qa_csv, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        qvec = service.embedder.embed([r["question"]])[0]
        ranked = [c.document_name for c, _ in service.store.search(qvec, k)]
        if r["type"] == "couverte":
            covered += 1
            if r["expected_document"] in ranked:
                hits += 1
                rr += 1 / (ranked.index(r["expected_document"]) + 1)
        else:
            unanswerable += 1
            refus_ok += service.ask(r["question"]).abstained
    return {
        f"hit_rate@{k}": hits / covered if covered else None,
        "mrr": rr / covered if covered else None,
        "refus_correct": refus_ok / unanswerable if unanswerable else None,
        "n_couvertes": covered,
        "n_sans_reponse": unanswerable,
    }


if __name__ == "__main__":
    svc = RagService(threshold=float(sys.argv[3]) if len(sys.argv) > 3 else 0.3)
    svc.ingest_folder(sys.argv[1])
    print(evaluate(svc, sys.argv[2]))
