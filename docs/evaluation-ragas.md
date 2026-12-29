# Évaluation du Moteur RAG avec Ragas — Assistant IA EMSI

Ce document décrit la méthodologie, la configuration technique, les commandes et les résultats de l’évaluation du moteur RAG réalisée avec **Ragas**.

---

## 1. Objectif

Mesurer objectivement la qualité du moteur RAG sur des documents officiels de l’EMSI réellement indexés dans **PostgreSQL (`pgvector`)** :
- Vérifier que les bons passages sont retrouvés (`context_recall`, `context_precision`, `expected_document_hit_rate`).
- Vérifier que le LLM génère des réponses pertinentes et fidèles aux extraits sans halluciner (`answer_relevancy`, `faithfulness`).
- Valider le scénario obligatoire **T06** (refus explicite sur les questions hors corpus).

---

## 2. Jeu de test (`tests/qa_dataset.csv`)

Le jeu de données contient **10 questions** réparties en deux catégories :
- **8 questions `couverte`** portant sur 6 documents du corpus :
  - `Coefficients_5IIR-IADATA-s1.pdf`
  - `Ateliers CV - S2 26.pdf`
  - `Plaquette-IA2-EMSI-2026-2027.pdf` (2 questions)
  - `Directives des Examens.pdf` (2 questions)
  - `Plaquette-MBDS-EMSI-2026-2027.pdf`
  - `Guide CrossKnowledge VF.pdf`
- **2 questions `sans_reponse`** (hors corpus) pour tester l’abstention (**T06**) :
  - *« Quel est le tarif du parking souterrain ? »*
  - *« Quand est le rattrapage de Gestion de Projet en 4IIR CIR ? »*

Colonnes du CSV : `question,ground_truth,expected_document,type`.

---

## 3. Configuration technique (`scripts/evaluate_ragas.py`)

- **Moteur évalué** : `EmsiRagGateway` connecté à la base `pgvector` locale (`127.0.0.1:5433`), avec :
  - Embedder : `intfloat/multilingual-e5-small` (384 dimensions)
  - Seuil de similarité : `RAG_THRESHOLD=0.65`
  - Passages envoyés au LLM : `RAG_TOP_K=10`
  - Générateur : `OpenAICompatibleLLM` (`gemini-3.5-flash-lite`)
- **Juge Ragas** :
  - LLM juge : `ChatOpenAI` configuré sur `https://generativelanguage.googleapis.com/v1beta/openai/` avec `GEMINI_API_KEY`
  - Embeddings juge : `HuggingFaceEmbeddings("intfloat/multilingual-e5-small")`
  - `RunConfig(max_workers=1, timeout=120)` + pause `--delay 1.5` pour éviter les erreurs de quota `429`
  - `answer_relevancy.strictness = 1` *(nécessaire car l’endpoint compatible OpenAI de Gemini retourne `400 Bad Request` lorsque `n > 1`)*

---

## 4. Commandes pour reproduire l’évaluation

1. Démarrer PostgreSQL (`pgvector`) avec les documents déjà indexés :
   ```powershell
   docker compose up -d postgres
   ```
2. Installer les dépendances dans le `venv` :
   ```powershell
   .\venv\Scripts\python.exe -m pip install ragas langchain-openai langchain-huggingface datasets pgvector "psycopg[binary]"
   ```
3. Lancer l’évaluation :
   ```powershell
   .\venv\Scripts\python.exe scripts/evaluate_ragas.py
   ```

---

## 5. Résultats observés

### 5.1 Scores globaux (`docs/ragas_summary.json`)

| Indicateur | Score | Interprétation |
| --- | --- | --- |
| **`context_recall`** | **1,0000 (100 %)** | 100 % des faits attendus figurent dans les passages récupérés |
| **`expected_document_hit_rate`** | **1,0000 (100 %)** | Le document source attendu est retrouvé sur 8/8 questions |
| **`abstention_accuracy` (T06)** | **1,0000 (100 %)** | 2/2 refus propres hors corpus (`abstained=true`, `is_grounded=false`) |
| **`answer_relevancy`** | **0,9540 (95,4 %)** | Réponses très bien ciblées par rapport aux questions |
| **`faithfulness`** | **0,9167 (91,7 %)** | Très faible risque d’hallucination, réponses fidèles aux extraits |
| **`context_precision`** | **0,7344 (73,4 %)** | Bon passage présent dans le top 10, mais parfois classé plus bas sur les longues brochures |

### 5.2 Détail par question couverte (`docs/ragas_report.csv`)

| # | Question | `faithfulness` | `answer_relevancy` | `context_precision` | `context_recall` |
| --- | --- | --- | --- | --- | --- |
| 1 | Coefficient *Déploiement d'applications intelligentes* (5IIR S1) | 0,667 | 0,933 | 1,000 | 1,000 |
| 2 | Atelier de correction de CV (groupe 5 IADATA) | 1,000 | 0,980 | 1,000 | 1,000 |
| 3 | Débouchés du Master MIAGE IA2 | 1,000 | 1,000 | 0,125 | 1,000 |
| 4 | Objectifs de la formation MIAGE IA2 | 1,000 | 0,876 | 0,667 | 1,000 |
| 5 | Retard toléré en salle d'examen | 0,667 | 0,962 | 1,000 | 1,000 |
| 6 | Sanction en cas de fraude à l'examen | 1,000 | 0,955 | 1,000 | 1,000 |
| 7 | Débouchés du master MBDS | 1,000 | 0,981 | 0,583 | 1,000 |
| 8 | Accès à la plateforme CrossKnowledge | 1,000 | 0,945 | 0,500 | 1,000 |

### 5.3 Analyse et piste d’amélioration
- **Points forts** : le pipeline d’extraction hiérarchique (`eduai_pipeline`) + recherche hybride retrouve systématiquement le bon document (`100 %`) et la réponse complète (`context_recall = 100 %`), tout en refusant proprement les questions hors corpus (`100 %`).
- **Axe d’amélioration** : sur les brochures multi-pages (`Plaquette-IA2`, `Plaquette-MBDS`, `Guide CrossKnowledge`), certains chunks introductifs ou de syllabus remontent avant le chunk contenant exactement la réponse (`context_precision` à `0,734`). L’ajout d’un *reranker* dédié (ex. cross-encoder) permettrait de remonter encore ces passages en tête de classement.

---

## 6. Fichiers générés

- Résumé JSON : [`docs/ragas_summary.json`](ragas_summary.json)
- Rapport détaillé CSV : [`docs/ragas_report.csv`](ragas_report.csv)
