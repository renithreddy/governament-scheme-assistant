import glob, json, os, re, unicodedata
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

FIELDS = ["details", "benefits", "eligibility", "application_process"]
QUOTES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})
NEAR_THRESHOLD = 0.92

def get_status(row):
    text = " ".join(str(row.get(c) or "") for c in FIELDS)
    return "closed" if re.search(r"this scheme is closed", text, re.I) else row.get("status", "")

def cut_footer(s):
    return re.split(r"\n?Was this helpful\?", s)[0]

def normalize(s):
    s = unicodedata.normalize("NFKC", s).translate(QUOTES)
    s = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", s).replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    return re.sub(r"\s*\n\s*", "\n", s).strip()

def drop_leading_exclusions(s):
    lines = s.split("\n")
    return "\n".join(lines[1:]) if lines and lines[0].strip() == "Exclusions" else s

def fix_double_step(s):
    return re.sub(r"(Step\s*\d+\s*:\s*)(?:Step\s*\d+\s*:\s*)", r"\1", s)

def split_mode(s):
    lines, mode = s.split("\n"), []
    while lines and lines[0].strip() in ("Online", "Offline"):
        mode.append(lines.pop(0).strip())
    return ", ".join(mode), "\n".join(lines).strip()

def clean_row(r):
    r["status"] = get_status(r)
    for c in FIELDS:
        r[c] = normalize(fix_double_step(cut_footer(str(r.get(c) or ""))))
    r["eligibility"] = drop_leading_exclusions(r["eligibility"])
    r["application_mode"], r["application_process"] = split_mode(r["application_process"])
    return r

def flag_near_duplicates(df):
    text = (df["title"] + " " + df["details"] + " " + df["benefits"]).fillna("")
    X = TfidfVectorizer(stop_words="english", max_features=50000).fit_transform(text)
    df["near_dup_of"] = None
    for start in range(0, len(df), 500):
        sims = (X[start:start + 500] @ X.T).toarray()
        for i, row in enumerate(sims):
            g = start + i
            row[g:] = 0                                   # compare only with earlier rows
            j = row.argmax()
            if row[j] >= NEAR_THRESHOLD:
                df.at[g, "near_dup_of"] = df.at[j, "link"]
    print("Near duplicates flagged:", df["near_dup_of"].notna().sum())
    return df

if __name__ == "__main__":
    rows = []
    for f in glob.glob("data/*.json"):
        if os.path.basename(f).startswith(("schemes_", "quality_")):
            continue                                       # skip our own output files
        rows += json.load(open(f, encoding="utf-8"))
    print("Records in category files:", len(rows))

    rows = [clean_row(r) for r in rows if "details" in r]
    df = pd.DataFrame(rows)
    print("With details (scraped):", len(df))

    unavailable = df["unavailable"].fillna(False).astype(bool) if "unavailable" in df else False
    bad = (df["details"].str.len() < 30) | unavailable
    print("Removed empty/unavailable:", int(bad.sum()))
    df = df[~bad]

    before = len(df)                                       # same link in several categories: one row, all categories listed
    cats = df.groupby("link")["category"].agg(lambda x: sorted(set(x)))
    df = df.drop_duplicates("link").copy()
    df["category"] = df["link"].map(cats)
    print("Duplicate links merged:", before - len(df))

    df = flag_near_duplicates(df.reset_index(drop=True))
    df.to_json("data/schemes_clean.json", orient="records", indent=2, force_ascii=False)
    print("Saved", len(df), "records to data/schemes_clean.json")