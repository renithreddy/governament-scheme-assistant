"""Embed scheme chunks into ChromaDB, incrementally.

Run from the project root:
    python src/embed.py section     # chunking strategy 1
    python src/embed.py fixed       # chunking strategy 2

Each strategy gets its own collection (schemes_section, schemes_fixed) so evaluate.py can compare them.
Only new or changed schemes are re-embedded (detected by content hash). Removed/closed schemes are deleted.
Old chunks are deleted only AFTER the new embeddings were created successfully.
"""
import datetime
import json
import sqlite3
import sys

import chromadb
from sentence_transformers import SentenceTransformer

from chunking import STRATEGIES

DB, VDIR = "data/schemes.db", "data/vectordb"
RUN_LOG = "data/pipeline_runs.log"
MODEL = "intfloat/multilingual-e5-small"      # CPU-friendly; bigger option: multilingual-e5-base
TOKEN_LIMIT = 512
NO_MIN, NO_MAX, NO_INCOME = -1, 200, 10**12   # stand-ins for "no limit found" (Chroma rejects None)
BATCH = 64


def metadata(r, kind):
    return {
        "scheme_id": r["scheme_id"], "chunk_type": kind, "hash": r["content_hash"],
        "state": r.get("state") or "unknown", "gender": r.get("gender") or "any",
        "min_age": r["min_age"] if r.get("min_age") is not None else NO_MIN,
        "max_age": r["max_age"] if r.get("max_age") is not None else NO_MAX,
        "max_income": r["max_income"] if r.get("max_income") is not None else NO_INCOME,
    }


def log_run(entry):
    with open(RUN_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def main(strategy):
    chunker = STRATEGIES[strategy]
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(
        "SELECT * FROM schemes WHERE COALESCE(status,'') != 'closed'").fetchall()]
    print(f"[{strategy}] {len(rows)} open schemes in table")

    col = chromadb.PersistentClient(VDIR).get_or_create_collection(
        f"schemes_{strategy}", metadata={"hnsw:space": "cosine"})

    # what is already stored: scheme_id -> hash
    stored = {m["scheme_id"]: m["hash"] for m in col.get(include=["metadatas"])["metadatas"]}

    current = {r["scheme_id"]: r for r in rows}
    gone = [sid for sid in stored if sid not in current]                 # removed or now closed
    changed = [sid for sid, r in current.items()
               if sid in stored and stored[sid] != r["content_hash"]]
    new = [sid for sid in current if sid not in stored]
    todo = new + changed
    print(f"new: {len(new)} | changed: {len(changed)} | removed: {len(gone)} | "
          f"unchanged: {len(current) - len(todo)}")

    ids, docs, metas, embs = [], [], [], []
    over_limit = 0
    try:
        # 1) build and embed everything first (nothing is deleted yet)
        if todo:
            model = SentenceTransformer(MODEL)
            for sid in todo:
                r = current[sid]
                for i, (kind, text) in enumerate(chunker(r)):
                    ids.append(f"{sid}:{kind}:{i}")
                    docs.append(text)
                    metas.append(metadata(r, kind))
            over_limit = sum(
                len(model.tokenizer.encode(d, add_special_tokens=False)) > TOKEN_LIMIT for d in docs)
            print(f"embedding {len(docs)} chunks ({over_limit} over {TOKEN_LIMIT} tokens, "
                  f"these get truncated)...")
            for s in range(0, len(docs), BATCH):
                e = model.encode(["passage: " + d for d in docs[s:s + BATCH]], batch_size=8,
                                 normalize_embeddings=True, show_progress_bar=True)
                embs.extend(e.tolist())

        # 2) swap: only now remove the old versions and insert the new ones
        for sid in gone + changed:
            col.delete(where={"scheme_id": sid})
        for s in range(0, len(ids), BATCH):
            col.upsert(ids=ids[s:s + BATCH], documents=docs[s:s + BATCH],
                       embeddings=embs[s:s + BATCH], metadatas=metas[s:s + BATCH])
        status, error = "ok", None
    except Exception as exc:                      # a failed run leaves the old index untouched
        status, error = "failed", str(exc)
        print("RUN FAILED, existing data left unchanged:", exc)

    log_run({"date": datetime.datetime.now().isoformat(timespec="seconds"), "strategy": strategy,
             "new": len(new), "changed": len(changed), "removed": len(gone),
             "chunks_added": len(ids) if status == "ok" else 0,
             "chunks_over_limit": over_limit, "status": status, "error": error})
    print("Chunks in vector store:", col.count())


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in STRATEGIES:
        print("Usage: python src/embed.py <section|fixed>")
        sys.exit(1)
    main(sys.argv[1])