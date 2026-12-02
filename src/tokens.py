"""Tokenization analysis.

Answers: how many tokens is a scheme? Do different tokenizers disagree?
How many chunks are over the embedding model's 512-token limit, per chunking strategy?

Run from the project root:  python src/tokens.py
Output: printed table + data/token_report.json (use these numbers in the README).
"""
import json
import sqlite3
import statistics

from transformers import AutoTokenizer

from chunking import STRATEGIES

DB = "data/schemes.db"
REPORT = "data/token_report.json"
LIMIT = 512
TOKENIZERS = {
    "e5-multilingual (xlm-roberta)": "intfloat/multilingual-e5-base",
    "bert-base-uncased": "bert-base-uncased",
}


def load_rows():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT * FROM schemes WHERE COALESCE(status,'') != 'closed'").fetchall()
    return [dict(r) for r in rows]


def full_text(r):
    return "\n".join((r.get(c) or "") for c in
                     ("name", "short_description", "description_text",
                      "benefits_text", "eligibility_text", "how_to_apply"))


def summarize(counts):
    return {
        "items": len(counts),
        "mean": round(statistics.mean(counts), 1),
        "median": statistics.median(counts),
        "max": max(counts),
        f"over_{LIMIT}": sum(c > LIMIT for c in counts),
    }


def load_tokenizer(name):
    tok = AutoTokenizer.from_pretrained(name)
    tok.model_max_length = 10**6        # silence the "too long" warning, we only count
    return tok


def count(tok, text):
    return len(tok.encode(text, add_special_tokens=False))


if __name__ == "__main__":
    rows = load_rows()
    print(f"{len(rows)} open schemes\n")
    report = {"schemes": {}, "chunks": {}}

    # 1) Whole-scheme token counts, per tokenizer
    toks = {label: load_tokenizer(name) for label, name in TOKENIZERS.items()}
    for label, tok in toks.items():
        counts = [count(tok, full_text(r)) for r in rows]
        report["schemes"][label] = summarize(counts)
        print(f"[schemes] {label}: {report['schemes'][label]}")

    # 2) Chunk token counts per strategy (using the embedding model's tokenizer)
    e5 = toks["e5-multilingual (xlm-roberta)"]
    print()
    for strategy, chunker in STRATEGIES.items():
        counts = [count(e5, text) for r in rows for _, text in chunker(r)]
        report["chunks"][strategy] = summarize(counts)
        print(f"[chunks:{strategy}] {report['chunks'][strategy]}")

    json.dump(report, open(REPORT, "w", encoding="utf-8"), indent=2)
    print(f"\nSaved {REPORT}")
    print("Tip: chunks over 512 tokens get truncated by the embedding model, so fewer is better.")