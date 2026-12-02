"""Filter by the user's profile, then search by meaning.

Command line (from the project root):
    python src/search.py <state> <gender> <age> <what you need...>
    python src/search.py Telangana female 20 money for college
    python src/search.py Gujarat any 30 loan to buy an auto rickshaw

Use state "Central" for none/unknown, gender: male | female | any.
"""
import sqlite3
import sys

import chromadb
from sentence_transformers import SentenceTransformer

VDIR, DB = "data/vectordb", "data/schemes.db"
MODEL = "intfloat/multilingual-e5-small"        # must match embed.py
COLLECTION = "schemes_section"
N_CHUNKS = 30                                    # chunks fetched, then collapsed to unique schemes


def profile_filter(p):
    """Eligibility filter. Schemes with unknown state or no age limit are kept; search ranks them."""
    return {"$and": [
        {"state": {"$in": [p["state"], "Central", "unknown"]}},
        {"gender": {"$in": [p["gender"], "any"]}},
        {"min_age": {"$lte": p["age"]}},
        {"max_age": {"$gte": p["age"]}},
    ]}


class SchemeSearch:
    def __init__(self, collection=COLLECTION):
        self.model = SentenceTransformer(MODEL)
        self.col = chromadb.PersistentClient(VDIR).get_collection(collection)
        self.con = sqlite3.connect(DB)
        self.con.row_factory = sqlite3.Row

    def search(self, profile, query, top_k=5):
        emb = self.model.encode(["query: " + query], normalize_embeddings=True).tolist()
        res = self.col.query(query_embeddings=emb, n_results=N_CHUNKS,
                             where=profile_filter(profile),
                             include=["metadatas", "distances"])
        best = {}                                # scheme_id -> best (smallest) distance
        for m, d in zip(res["metadatas"][0], res["distances"][0]):
            sid = m["scheme_id"]
            if sid not in best or d < best[sid]:
                best[sid] = d
        ranked = sorted(best.items(), key=lambda kv: kv[1])[:top_k]

        results = []
        for sid, dist in ranked:
            row = self.con.execute("SELECT * FROM schemes WHERE scheme_id = ?", (sid,)).fetchone()
            if row is None:
                continue
            r = dict(row)
            results.append({
                "scheme_id": sid,
                "score": round(1 - dist, 3),     # cosine similarity, higher is better
                "name": r.get("name"),
                "state": r.get("state"),
                "category": r.get("category"),
                "benefits": r.get("benefits_text"),
                "eligibility": r.get("eligibility_text"),
                "how_to_apply": r.get("how_to_apply"),
                "link": r.get("official_link"),
                "date_scraped": r.get("date_scraped"),
            })
        return results


def short(text, n=160):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[:n] + "..."


if __name__ == "__main__":
    if len(sys.argv) < 5:
        print(__doc__)
        sys.exit(1)
    profile = {"state": sys.argv[1], "gender": sys.argv[2].lower(), "age": int(sys.argv[3])}
    query = " ".join(sys.argv[4:])

    searcher = SchemeSearch()
    print(f"Profile: {profile} | Query: {query}\n")
    for i, r in enumerate(searcher.search(profile, query), 1):
        print(f"{i}. {r['name']}  [{r['scheme_id']}]  ({r['state']}, score {r['score']})")
        print(f"   Benefits:    {short(r['benefits'])}")
        print(f"   Eligibility: {short(r['eligibility'])}")
        print(f"   Link: {r['link']}\n")