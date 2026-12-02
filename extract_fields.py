import hashlib, json, os, re, datetime
import pandas as pd

SRC, OUT = "data/schemes_clean.json", "data/schemes_structured"
STATES = ("Andhra Pradesh,Arunachal Pradesh,Assam,Bihar,Chhattisgarh,Goa,Gujarat,Haryana,Himachal Pradesh,"
          "Jharkhand,Karnataka,Kerala,Madhya Pradesh,Maharashtra,Manipur,Meghalaya,Mizoram,Nagaland,Odisha,"
          "Punjab,Rajasthan,Sikkim,Tamil Nadu,Telangana,Tripura,Uttar Pradesh,Uttarakhand,West Bengal,"
          "Andaman and Nicobar Islands,Chandigarh,Dadra and Nagar Haveli and Daman and Diu,Delhi,"
          "Jammu and Kashmir,Ladakh,Lakshadweep,Puducherry").split(",")
ALIASES = {"Jammu & Kashmir": "Jammu and Kashmir", "Pondicherry": "Puducherry", "Orissa": "Odisha",
           "Uttaranchal": "Uttarakhand", "Andaman & Nicobar": "Andaman and Nicobar Islands"}
CANON = {s.lower(): s for s in STATES} | {k.lower(): v for k, v in ALIASES.items()}
STATE_RE = re.compile(r"(?<!New )\b(" + "|".join(re.escape(n) for n in sorted(CANON, key=len, reverse=True)) + r")\b", re.I)
CENTRAL_RE = re.compile(r"Government of India|Govt\.? of India|Ministry of|Central (?:Government|Sector)", re.I)

def find_state(r):
    text = " ".join([r["title"], r.get("description") or "", r["details"][:600]])
    m, c = STATE_RE.search(text), CENTRAL_RE.search(text)
    if m and (not c or m.start() < c.start()):
        return CANON[m.group(1).lower()]
    return "Central" if c else "unknown"

FEMALE = re.compile(r"\b(women|woman|female|girls?|widows?|fisherwomen)\b", re.I)
MALE = re.compile(r"\b(male|men|man|boys?)\b", re.I)

def find_gender(r):
    text = r["title"] + " " + r["eligibility"]
    f, m = bool(FEMALE.search(text)), bool(MALE.search(text))
    return "female" if f and not m else "male" if m and not f else "any"

AGE_LINE = re.compile(r"\b(ages?|aged)\b", re.I)
RANGE = re.compile(r"(\d{1,3})\s*(?:years?)?\s*(?:to|and|-|–)\s*(\d{1,3})")
MIN = [re.compile(p, re.I) for p in (
    r"(?:not less than|at least|atleast|minimum(?: age)?(?: of)?|above|over|(?<!not )more than)\s*(\d{1,3})",
    r"(\d{1,3})\s*years?\s*(?:and|or)\s*(?:above|older|more|over)")]
MAX = re.compile(r"(?:not more than|not exceed(?:ing)?|up to|upto|below|under|younger than|maximum(?: age)?(?: of)?|(?<!not )less than)\s*(\d{1,3})", re.I)

def find_ages(text):
    lo = hi = None
    for line in text.split("\n"):
        if not AGE_LINE.search(line) or "₹" in line or "income" in line.lower():
            continue
        m = RANGE.search(line)
        if m and 0 < int(m[1]) < int(m[2]) <= 120:
            return int(m[1]), int(m[2])
        for p in MIN:
            m = p.search(line)
            if m and lo is None and int(m[1]) <= 120:
                lo = int(m[1])
        m = MAX.search(line)
        if m and hi is None and int(m[1]) <= 120:
            hi = int(m[1])
    return lo, hi

def find_income(text):
    for line in text.split("\n"):
        if "income" in line.lower():
            m = re.search(r"(?:₹|Rs\.?)\s*(\d[\d,]*(?:\.\d+)?)\s*(lakh)?", line, re.I)
            if m:
                val = float(m[1].replace(",", ""))
                return int(val * 100000) if m[2] else int(val)
    return None

def content_hash(r):
    parts = [r["title"], r["details"], r["benefits"], r["eligibility"], r["application_process"]]
    return hashlib.sha256("\n".join(parts).lower().encode("utf-8")).hexdigest()[:16]

if __name__ == "__main__":
    rows = json.load(open(SRC, encoding="utf-8"))
    old = {}
    if os.path.exists(OUT + ".json"):                     # keep first-seen date for existing schemes
        old = {r["scheme_id"]: r["date_scraped"] for r in json.load(open(OUT + ".json", encoding="utf-8"))}
    today = datetime.date.today().isoformat()

    out = []
    for r in rows:
        sid = r["link"].rstrip("/").split("/")[-1]
        lo, hi = find_ages(r["eligibility"])
        cats = r["category"] if isinstance(r["category"], list) else [r["category"]]
        out.append({
            "scheme_id": sid, "name": r["title"], "state": find_state(r),
            "category": "; ".join(cats), "gender": find_gender(r),
            "min_age": lo, "max_age": hi,
            "tags": r.get("tags") or "",
            "max_income": find_income(r["eligibility"]),
            "eligibility_text": r["eligibility"], "benefits_text": r["benefits"],
            "documents_text": "",                          # not scraped (see note)
            "how_to_apply": r["application_process"], "official_link": r["link"],
            "date_scraped": old.get(sid, today), "content_hash": content_hash(r),
            "application_mode": r.get("application_mode", ""), "status": r.get("status", ""),
            "near_dup_of": r.get("near_dup_of"),
            "description_text": r["details"],
            "short_description": r.get("description") or "",
        })

    df = pd.DataFrame(out)
    df.to_json(OUT + ".json", orient="records", indent=2, force_ascii=False)
    df.to_csv(OUT + ".csv", index=False)
    print(f"Saved {len(df)} records")
    print("state unknown:", (df.state == "unknown").sum(), "| central:", (df.state == "Central").sum())
    print("gender restricted:", (df.gender != "any").sum())
    print("min_age found:", df.min_age.notna().sum(), "| max_age found:", df.max_age.notna().sum())