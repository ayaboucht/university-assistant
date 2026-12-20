# Service RAG – Assistant IA EMSI (partie Fatima)

## Contrat de réponse (à fixer avec Aya et Rihab)
`RagAnswer { answer, sources[{document_name, page, excerpt}], is_grounded, abstained }`

## Utilisation
```python
from emsi_rag import RagService
from emsi_rag.embeddings import SentenceTransformerEmbedder
from emsi_rag.store import PgVectorStore
from emsi_rag.llm import OpenAICompatibleLLM

emb = SentenceTransformerEmbedder("intfloat/multilingual-e5-small")   # dim 384
svc = RagService(embedder=emb,
                 store=PgVectorStore("postgresql://user:pwd@db:5432/emsi", emb.dim),
                 llm=OpenAICompatibleLLM(),   # LLM_BASE_URL, LLM_API_KEY, LLM_MODEL dans .env
                 threshold=0.80)              # À CALIBRER avec l'évaluation
svc.ingest_folder("data/")                    # dossiers = catégories
print(svc.ask("Quand sont les examens du S2 ?"))
```
Sans rien installer de plus : `RagService()` utilise l'embedder lexical, le store mémoire et le LLM extractif (tests).

## Tests et évaluation
    pytest -q
    python -m emsi_rag.evaluate data tests/qa_dataset.csv 0.3

## Points d'attention
- Le seuil de similarité dépend de l'embedder : le recalibrer (notebooks/) dès qu'on change de modèle.
- Les PDF de planning (tableaux) ressortent en texte désordonné : prévoir un traitement dédié ou une version texte propre.
- Le guide CrossKnowledge contient un mot de passe en clair : masqué à l'indexation, à signaler à Aabla.
- Les listes d'admis et résultats sont nominatives : ne pas indexer sans validation.

## PDF scannés et tableaux
`emsi_rag/pdf_advanced.py` (appelé automatiquement pour les .pdf) :
- page sans texte (< 40 caractères) => OCR Tesseract (fra+eng, 300 dpi) après effacement des traits de grille ;
- tableau => 1 chunk par LIGNE, réécrite en phrase avec son contexte et ses en-têtes
  (`[Planning ... S2] Jour: Mercredi 03 Juin 2026 ; Matière: ... ; Horaire: ...`) ;
- cellule vide (fusionnée) => reprend la valeur de la ligne du dessus (1re colonne) ;
- rapport par fichier (`svc.last_report`) : pages texte / OCR / tableaux / lignes.
Prérequis système : `tesseract-ocr tesseract-ocr-fra poppler-utils` ; pip : `pdfplumber pytesseract pdf2image pillow`.
Toujours vérifier à l'œil quelques chunks de chaque vrai PDF (surtout scannés) avant de les indexer.

## Conversion des PDF difficiles avec Gemini (recommandé)
    export GEMINI_API_KEY=...        # gratuite : aistudio.google.com/apikey
    python scripts/convert_pdfs_gemini.py  chemin/pdf_du_drive  data/converted
    python -m emsi_rag.evaluate data/converted tests/qa_dataset.csv
Puis indexer le dossier `data/converted` (`svc.ingest_folder(...)`). Relire les plannings avant indexation.
Les listes nominatives sont ignorées par défaut (`--include-nominative` seulement après validation d'Aabla).
