"""Évaluation du moteur RAG avec Ragas sur le jeu de questions tests/qa_dataset.csv.

Prérequis dans le venv :
    pip install ragas langchain-openai langchain-huggingface datasets python-dotenv
    pip install numpy pypdf python-docx pdfplumber pgvector sentence-transformers

Prérequis runtime :
    Le conteneur PostgreSQL (pgvector) doit être démarré (`docker compose up -d postgres`)
    avec les documents de référence déjà indexés, et GEMINI_API_KEY renseignée dans .env.

Usage :
    python scripts/evaluate_ragas.py
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
RAG_DIR = ROOT_DIR / "rag"

for path in (str(BACKEND_DIR), str(RAG_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)


def _build_database_url() -> str:
    """Construit l’URL PostgreSQL locale vers le conteneur Docker (port 5433)."""
    if os.getenv("EVAL_DATABASE_URL"):
        return os.environ["EVAL_DATABASE_URL"]
    user = os.getenv("POSTGRES_USER", "emsi")
    password = os.getenv("POSTGRES_PASSWORD", "emsi_dev_password")
    db_name = os.getenv("POSTGRES_DB", "emsi_backend")
    port = os.getenv("POSTGRES_PORT", "5433")
    return f"postgresql+psycopg://{user}:{password}@127.0.0.1:{port}/{db_name}"


def load_dataset_rows(csv_path: Path) -> list[dict[str, str]]:
    """Charge les questions et vérités terrain depuis qa_dataset.csv."""
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        return [
            {key: (value or "").strip() for key, value in row.items()}
            for row in csv.DictReader(handle)
            if (row.get("question") or "").strip()
        ]


def run_evaluation(
    dataset_path: Path,
    output_csv: Path,
    output_json: Path,
    delay_seconds: float,
) -> int:
    """Exécute les questions sur EmsiRagGateway puis calcule les métriques Ragas."""
    load_dotenv(ROOT_DIR / ".env")

    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("LLM_API_KEY")
    if not gemini_key:
        print(
            "Erreur : GEMINI_API_KEY (ou LLM_API_KEY) doit être renseignée dans .env.",
            file=sys.stderr,
        )
        return 1

    from app.config import Settings
    from app.rag_bridge import EmsiRagGateway
    from langchain_huggingface import HuggingFaceEmbeddings
    from langchain_openai import ChatOpenAI
    from pydantic import SecretStr
    from ragas import EvaluationDataset, RunConfig, SingleTurnSample, evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import (
        answer_relevancy,
        context_precision,
        context_recall,
        faithfulness,
    )

    settings = Settings(
        rag_enabled=True,
        rag_embedder=os.getenv("RAG_EMBEDDER", "sentence_transformer"),
        rag_embedding_model=os.getenv(
            "RAG_EMBEDDING_MODEL", "intfloat/multilingual-e5-small"
        ),
        rag_threshold=float(os.getenv("RAG_THRESHOLD", "0.65")),
        rag_top_k=int(os.getenv("RAG_TOP_K", "10")),
        database_url=_build_database_url(),
        llm_base_url=os.getenv(
            "LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai"
        ),
        gemini_api_key=SecretStr(gemini_key),
        llm_model=os.getenv("LLM_MODEL", "gemini-3.5-flash-lite"),
    )

    print("Initialisation du moteur RAG (embedder + pgvector + Gemini)...")
    gateway = EmsiRagGateway(settings)

    rows = load_dataset_rows(dataset_path)
    print(f"{len(rows)} questions chargées depuis {dataset_path}.")

    covered_samples: list[SingleTurnSample] = []
    covered_meta: list[dict[str, object]] = []
    abstention_results: list[dict[str, object]] = []

    for idx, row in enumerate(rows, start=1):
        question = row["question"]
        ground_truth = row.get("ground_truth", "")
        expected_doc = row.get("expected_document", "")
        q_type = row.get("type", "couverte")

        print(f"[{idx}/{len(rows)}] ({q_type}) {question}")
        hits = gateway._service.retrieve(question)
        contexts = [chunk.text for chunk, _score in hits]
        rag_answer = gateway.ask(question)

        retrieved_docs = [chunk.document_name for chunk, _ in hits]
        doc_hit = bool(expected_doc and expected_doc in retrieved_docs)

        if q_type == "sans_reponse":
            abstention_results.append(
                {
                    "question": question,
                    "abstained": rag_answer.abstained,
                    "is_grounded": rag_answer.is_grounded,
                    "answer": rag_answer.answer,
                    "passed": bool(rag_answer.abstained and not rag_answer.is_grounded),
                }
            )
        else:
            covered_samples.append(
                SingleTurnSample(
                    user_input=question,
                    response=rag_answer.answer,
                    retrieved_contexts=contexts or ["Aucun passage retrouvé."],
                    reference=ground_truth,
                )
            )
            covered_meta.append(
                {
                    "question": question,
                    "expected_document": expected_doc,
                    "expected_doc_retrieved": doc_hit,
                    "abstained": rag_answer.abstained,
                    "sources": ", ".join(s.document_name for s in rag_answer.sources),
                }
            )

        if delay_seconds > 0 and idx < len(rows):
            time.sleep(delay_seconds)

    summary: dict[str, object] = {
        "total_questions": len(rows),
        "covered_questions": len(covered_samples),
        "out_of_corpus_questions": len(abstention_results),
    }

    if abstention_results:
        passed_refusals = sum(1 for item in abstention_results if item["passed"])
        summary["abstention_accuracy"] = round(
            passed_refusals / len(abstention_results), 4
        )
        print(
            f"\nRefus hors corpus (T06) : {passed_refusals}/{len(abstention_results)} "
            f"({summary['abstention_accuracy']:.0%})"
        )

    if covered_samples:
        print(
            "\nÉvaluation Ragas en cours (faithfulness, answer_relevancy, "
            "context_precision, context_recall)..."
        )
        judge_llm = LangchainLLMWrapper(
            ChatOpenAI(
                base_url=settings.llm_base_url.rstrip("/") + "/",
                api_key=gemini_key,
                model=settings.llm_model,
                temperature=0,
            )
        )
        judge_embeddings = LangchainEmbeddingsWrapper(
            HuggingFaceEmbeddings(model_name=settings.rag_embedding_model)
        )

        answer_relevancy.strictness = 1
        ragas_dataset = EvaluationDataset(samples=covered_samples)
        result = evaluate(
            dataset=ragas_dataset,
            metrics=[
                faithfulness,
                answer_relevancy,
                context_precision,
                context_recall,
            ],
            llm=judge_llm,
            embeddings=judge_embeddings,
            run_config=RunConfig(max_workers=1, timeout=120),
        )

        df = result.to_pandas()
        for key in (
            "expected_document",
            "expected_doc_retrieved",
            "abstained",
            "sources",
        ):
            df[key] = [meta[key] for meta in covered_meta]

        output_csv.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(output_csv, index=False, encoding="utf-8-sig")

        metric_cols = [
            col
            for col in (
                "faithfulness",
                "answer_relevancy",
                "context_precision",
                "context_recall",
            )
            if col in df.columns
        ]
        ragas_scores = {
            col: round(float(df[col].mean(skipna=True)), 4) for col in metric_cols
        }
        summary["ragas_scores"] = ragas_scores
        summary["expected_document_hit_rate"] = round(
            sum(1 for m in covered_meta if m["expected_doc_retrieved"])
            / len(covered_meta),
            4,
        )

        print("\n=== Résultats Ragas ===")
        for name, score in ragas_scores.items():
            print(f"  - {name}: {score:.4f}")
        print(
            f"  - expected_document_hit_rate: "
            f"{summary['expected_document_hit_rate']:.0%}"
        )
        print(f"\nRapport détaillé enregistré dans : {output_csv}")

    summary["abstention_details"] = abstention_results
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Résumé JSON enregistré dans : {output_json}")
    return 0


def main() -> int:
    """Point d’entrée CLI."""
    parser = argparse.ArgumentParser(description="Évaluation Ragas du moteur RAG.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=ROOT_DIR / "tests" / "qa_dataset.csv",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=ROOT_DIR / "docs" / "ragas_report.csv",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=ROOT_DIR / "docs" / "ragas_summary.json",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.5,
        help="Pause en secondes entre chaque question pour limiter les erreurs 429.",
    )
    args = parser.parse_args()
    return run_evaluation(args.dataset, args.output_csv, args.output_json, args.delay)


if __name__ == "__main__":
    raise SystemExit(main())
