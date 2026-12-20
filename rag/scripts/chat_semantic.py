"""Chatbot RAG complet : embeddings multilingues (e5) + réponse rédigée par Gemini.
Usage :  python scripts\\chat_semantic.py data\\converted
Options : --reindex (refaire l'index)  --lexical (sans modèle, pour tester)  --seuil 0.80
Variables : GEMINI_API_KEY, GEMINI_MODEL (ex. gemini-3.5-flash-lite)"""
import argparse
import os
import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from emsi_rag import RagService  # noqa: E402
from emsi_rag.embeddings import HashingEmbedder  # noqa: E402
from emsi_rag.llm import ExtractiveLLM, OpenAICompatibleLLM  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("folder", nargs="?", default="data/converted")
ap.add_argument("--reindex", action="store_true")
ap.add_argument("--lexical", action="store_true")
ap.add_argument("--debug", action="store_true", help="affiche les passages trouvés")
ap.add_argument("--seuil", type=float, default=None)
a = ap.parse_args()

if a.lexical:
    emb, default_thr = HashingEmbedder(), 0.30
else:
    from emsi_rag.embeddings import SentenceTransformerEmbedder
    print("Chargement du modèle d'embeddings (1re fois : téléchargement, quelques minutes)...")
    emb, default_thr = SentenceTransformerEmbedder("intfloat/multilingual-e5-small"), 0.80
thr = a.seuil if a.seuil is not None else default_thr

if os.environ.get("GEMINI_API_KEY"):
    llm = OpenAICompatibleLLM(
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        api_key=os.environ["GEMINI_API_KEY"],
        model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
    )
else:
    print("(GEMINI_API_KEY absente : réponses = meilleur extrait, sans rédaction)")
    llm = ExtractiveLLM()

svc = RagService(embedder=emb, llm=llm, threshold=thr, top_k=10, chunk_size=350, chunk_overlap=0)
cache = Path(a.folder) / ("index_lexical.pkl" if a.lexical else "index_e5.pkl")
if cache.exists() and not a.reindex:
    svc.store.chunks, svc.store.vecs = pickle.loads(cache.read_bytes())
    print(f"Index chargé depuis le cache : {len(svc.store.chunks)} passages.")
    # fichiers modifiés depuis la création du cache : réindexés seuls (rapide)
    base = cache.stat().st_mtime
    newer = [p for p in Path(a.folder).rglob("*")
             if p.suffix.lower() in (".md", ".txt", ".pdf", ".docx") and p.stat().st_mtime > base]
    for p in newer:
        n = svc.ingest_file(p, category=p.parent.name)
        print(f"  mis à jour : {p.name} ({n} passages)")
    if newer:
        cache.write_bytes(pickle.dumps((svc.store.chunks, svc.store.vecs)))
else:
    print("Indexation en cours (peut durer plusieurs minutes avec e5)...")
    stats = svc.ingest_folder(a.folder)
    cache.write_bytes(pickle.dumps((svc.store.chunks, svc.store.vecs)))
    print(f"{len(stats)} documents, {sum(stats.values())} passages indexés.")
print(f"Seuil de pertinence : {thr}\n")

while True:
    q = input("Question > ").strip()
    if q.lower() in ("q", "quit", ""):
        break
    try:
        qv = emb.embed([q], is_query=True)[0]
    except TypeError:
        qv = emb.embed([q])[0]
    best = svc.store.search(qv, 1)
    print(f"(meilleur score : {best[0][1]:.3f})" if best else "(index vide)")
    if a.debug:
        for c, sc in svc.retrieve(q)[:5]:
            print(f"  [{sc:.2f}] {c.document_name} p{c.page}: {c.text[:140]}")
    try:
        r = svc.ask(q)
    except Exception as e:  # quota Gemini, réseau...
        print("Erreur du LLM :", str(e)[:200], "\n")
        continue
    print("\nRéponse :", r.answer)
    print("Refus prudent" if r.abstained else "Sources :")
    for s in r.sources:
        print(f"  - {s.document_name} (page {s.page})")
    print()
