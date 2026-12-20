"""Évalue le RAG sur un jeu de questions.
Usage :  python scripts\\evaluate_semantic.py data\\converted qa_dataset.csv
Options : --no-llm (recherche seulement, sans Gemini)  --lexical (sans modèle, tests)  --pause 2
Colonnes du CSV : question, expected_document (plusieurs : a|b), type (couverte | sans_reponse), notes
Écrit  data\\evaluation_resultats.csv  : à relire pour noter si chaque réponse est correcte."""
import argparse
import csv
import os
import pickle
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from emsi_rag import RagService  # noqa: E402
from emsi_rag.embeddings import HashingEmbedder  # noqa: E402
from emsi_rag.llm import ExtractiveLLM, OpenAICompatibleLLM  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("folder")
ap.add_argument("qa_csv")
ap.add_argument("--no-llm", action="store_true")
ap.add_argument("--lexical", action="store_true")
ap.add_argument("--pause", type=float, default=2.0, help="secondes entre deux appels Gemini (quota)")
ap.add_argument("--seuil", type=float, default=None)
ap.add_argument("--out", default=None)
a = ap.parse_args()

if a.lexical:
    emb, thr = HashingEmbedder(), 0.30
else:
    from emsi_rag.embeddings import SentenceTransformerEmbedder
    emb, thr = SentenceTransformerEmbedder("intfloat/multilingual-e5-small"), 0.80
thr = a.seuil if a.seuil is not None else thr

use_llm = not a.no_llm and bool(os.environ.get("GEMINI_API_KEY"))
if use_llm:
    llm = OpenAICompatibleLLM(base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                              api_key=os.environ["GEMINI_API_KEY"],
                              model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"))
else:
    llm = ExtractiveLLM()
    print("(Sans Gemini : seules les mesures de recherche sont fiables.)")

svc = RagService(embedder=emb, llm=llm, threshold=thr, top_k=10, chunk_size=350, chunk_overlap=0)
cache = Path(a.folder) / ("index_lexical.pkl" if a.lexical else "index_e5.pkl")
if cache.exists():
    svc.store.chunks, svc.store.vecs = pickle.loads(cache.read_bytes())
    base = cache.stat().st_mtime
    for p in Path(a.folder).rglob("*"):
        if p.suffix.lower() in (".md", ".txt", ".pdf", ".docx") and p.stat().st_mtime > base:
            svc.ingest_file(p, category=p.parent.name)
else:
    svc.ingest_folder(a.folder)
    cache.write_bytes(pickle.dumps((svc.store.chunks, svc.store.vecs)))

rows = list(csv.DictReader(open(a.qa_csv, encoding="utf-8-sig")))
out_rows, cov, san = [], [], []
for i, r in enumerate(rows, 1):
    q, kind = r["question"].strip(), r["type"].strip()
    expected = [x.strip() for x in r.get("expected_document", "").split("|") if x.strip()]
    hits = svc.retrieve(q)
    docs = list(dict.fromkeys(c.document_name for c, _ in hits))  # documents distincts, par pertinence
    rank = next((docs.index(d) + 1 for d in expected if d in docs), None)
    res = {"n": i, "type": kind, "question": q, "expected": "|".join(expected),
           "rank_doc": rank or "", "etat": "", "reponse": "", "sources": "", "source_ok": "", "verifie_oui_non": ""}
    if use_llm:
        ans = svc.ask(q)
        time.sleep(a.pause)
        res["etat"] = "refus" if ans.abstained else ("precision" if not ans.is_grounded else "reponse")
        res["reponse"] = ans.answer.replace("\n", " ")
        res["sources"] = " | ".join(f"{s.document_name} p{s.page}" for s in ans.sources)
        res["source_ok"] = int(any(s.document_name in expected for s in ans.sources)) if expected else ""
    else:
        res["etat"] = "refus" if not hits else "reponse"
    (cov if kind == "couverte" else san).append(res)
    out_rows.append(res)
    print(f"{i:2d}. [{kind[:4]}] rang_doc={rank or '-'} etat={res['etat']:9s} {q[:70]}")

def pct(n, d):
    return f"{100 * n / d:.0f}%  ({n}/{d})" if d else "n/a"

print("\n=== RÉSULTATS ===")
if cov:
    print("Questions couvertes :", len(cov))
    print("  Bon document dans les 5 premiers (hit@5) :", pct(sum(1 for r in cov if r['rank_doc'] and r['rank_doc'] <= 5), len(cov)))
    print("  Rang moyen inverse (MRR)                 :", f"{sum(1 / r['rank_doc'] for r in cov if r['rank_doc']) / len(cov):.2f}")
    if use_llm:
        print("  Réponse donnée (ni refus ni précision)   :", pct(sum(1 for r in cov if r['etat'] == 'reponse'), len(cov)))
        print("  Bonne source citée                       :", pct(sum(1 for r in cov if r['source_ok'] == 1), len(cov)))
        print("  Refus à tort                             :", pct(sum(1 for r in cov if r['etat'] == 'refus'), len(cov)))
        print("  Demande de précision                     :", pct(sum(1 for r in cov if r['etat'] == 'precision'), len(cov)))
if san:
    print("Questions sans réponse :", len(san))
    print("  Refus correct :", pct(sum(1 for r in san if r['etat'] == 'refus'), len(san)))
    if use_llm:
        bad = [r['question'] for r in san if r['etat'] != 'refus']
        if bad:
            print("  Réponses à tort :", *bad, sep="\n    - ")
print(f"Seuil utilisé : {thr}")

out = Path(a.out) if a.out else Path(a.folder).parent / "evaluation_resultats.csv"
with open(out, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
    w.writeheader()
    w.writerows(out_rows)
print("Détail écrit dans :", out, "(ouvre-le dans Excel et remplis la dernière colonne)")
