"""Evaluate retrieval for each chunking strategy.

For every test question: filter by the user's profile (state, gender, age), search by meaning,
and check whether the expected scheme shows up in the top results.

Run from the project root (after embed.py was run for both strategies):
    python src/evaluate.py
Questions file: eval/questions.json  (see eval/questions_example.json for the format)
"""
import json

import chromadb
from sentence_transformers import SentenceTransformer

from chunking import STRATEGIES

VDIR = "data/vectordb"
MODEL = "intfloat/multilingual-e5-small"      # CPU-friendly; bigger option: multilingual-e5-base
QUESTIONS = "eval/questions.json"
N_CHUNKS = 30          # fetch this many chunks, then collapse to unique schemes


def profile_filter(p):
    """Eligibility filter from the user's profile. Unknown state or limits are kept (ranked by search)."""
    return {"$and": [
        {"state": {"$in": [p["state"], "Central", "unknown"]}},
        {"gender": {"$in": [p["gender"], "any"]}},
        {"min_age": {"$lte": p["age"]}},
        {"max_age": {"$gte": p["age"]}},
    ]}


def ranked_schemes(col, model, question, profile):
    emb = model.encode(["query: " + question], normalize_embeddings=True).tolist()
    res = col.query(query_embeddings=emb, n_results=N_CHUNKS,
                    where=profile_filter(profile), include=["metadatas"])
    seen = []
    for m in res["metadatas"][0]:
        if m["scheme_id"] not in seen:
            seen.append(m["scheme_id"])
    return seen


if __name__ == "__main__":
    questions = json.load(open(QUESTIONS, encoding="utf-8"))
    model = SentenceTransformer(MODEL)
    client = chromadb.PersistentClient(VDIR)
    print(f"{len(questions)} test questions\n")

    existing = [getattr(c, "name", c) for c in client.list_collections()]
    for strategy in STRATEGIES:
        if f"schemes_{strategy}" not in existing:
            print(f"skipping '{strategy}' (not embedded yet)\n")
            continue
        col = client.get_collection(f"schemes_{strategy}")
        hits = {1: 0, 3: 0, 5: 0}
        rr_sum, misses = 0.0, []
        for q in questions:
            ranking = ranked_schemes(col, model, q["question"], q["profile"])
            exp = q["expected"]
            rank = ranking.index(exp) + 1 if exp in ranking else None
            for k in hits:
                hits[k] += bool(rank and rank <= k)
            rr_sum += 1 / rank if rank else 0
            if not rank or rank > 3:
                misses.append((q["question"], exp, ranking[:3]))
        n = len(questions)
        print(f"== strategy: {strategy} ({col.count()} chunks) ==")
        print(f"hit@1 {hits[1]/n:.0%} | hit@3 {hits[3]/n:.0%} | hit@5 {hits[5]/n:.0%} | MRR {rr_sum/n:.2f}")
        for question, exp, got in misses:
            print(f"  MISS: '{question}' expected {exp}, got {got}")
        print()