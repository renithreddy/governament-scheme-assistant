"""Two chunking strategies for scheme records.

section : overview chunk(s) + eligibility chunk(s), cut at line breaks (character limit)
fixed   : one text per scheme cut into fixed-size word windows with overlap

Both return a list of (kind, text) tuples so the rest of the pipeline treats them the same.
"""

MAX_CHARS = 1200                       # section strategy: max characters per chunk
FIXED_WORDS, FIXED_OVERLAP = 180, 40   # fixed strategy: window size and overlap in words


def split_text(text, limit=MAX_CHARS):
    """Cut long text at line breaks into pieces under `limit` characters."""
    pieces, cur = [], ""
    for line in (text or "").split("\n"):
        if cur and len(cur) + len(line) + 1 > limit:
            pieces.append(cur)
            cur = ""
        while len(line) > limit:                      # one very long line
            pieces.append(line[:limit])
            line = line[limit:]
        cur = (cur + "\n" + line).strip("\n")
    if cur.strip():
        pieces.append(cur)
    return pieces


def chunks_by_section(r):
    """Strategy 1: respect the structure of the scheme (overview / eligibility)."""
    head = f"{r['name']} ({r['state']}; {r['category']})"
    if r.get("tags"):
        head += f"\nTags: {r['tags']}"
    body = "\n".join(x for x in (
        r.get("short_description"),
        r.get("description_text"),
        "Benefits:\n" + (r.get("benefits_text") or ""),
    ) if x)
    chunks = [("overview", f"{head}\n{p}") for p in split_text(body)]
    if (r.get("eligibility_text") or "").strip():
        chunks += [("eligibility", f"{r['name']}\nEligibility:\n{p}")
                   for p in split_text(r["eligibility_text"])]
    return chunks


def chunks_fixed(r):
    """Strategy 2: ignore structure, slide a fixed word window with overlap."""
    full = "\n".join(x for x in (
        r.get("short_description"),
        r.get("description_text"),
        "Benefits:\n" + (r.get("benefits_text") or ""),
        "Eligibility:\n" + (r.get("eligibility_text") or ""),
    ) if x)
    head = f"{r['name']} ({r['state']})"
    words = full.split()
    if not words:
        return [("fixed", head)]
    step = FIXED_WORDS - FIXED_OVERLAP
    out = []
    for start in range(0, len(words), step):
        out.append(("fixed", f"{head}\n{' '.join(words[start:start + FIXED_WORDS])}"))
        if start + FIXED_WORDS >= len(words):
            break
    return out


STRATEGIES = {"section": chunks_by_section, "fixed": chunks_fixed}