import json, sqlite3

SRC, DB = "data/schemes_structured.json", "data/schemes.db"

SCHEMA = """
DROP TABLE IF EXISTS schemes;
CREATE TABLE schemes (
    scheme_id         TEXT PRIMARY KEY,
    name              TEXT NOT NULL,
    state             TEXT,
    category          TEXT,
    gender            TEXT CHECK (gender IN ('any','male','female')),
    min_age           INTEGER,
    max_age           INTEGER,
    max_income        INTEGER,
    short_description TEXT,
    tags              TEXT,
    description_text  TEXT,
    eligibility_text  TEXT,
    benefits_text     TEXT,
    documents_text    TEXT,
    how_to_apply      TEXT,
    application_mode  TEXT,
    status            TEXT,
    near_dup_of       TEXT,
    official_link     TEXT,
    date_scraped      TEXT,
    content_hash      TEXT
);
CREATE INDEX idx_state  ON schemes(state);
CREATE INDEX idx_gender ON schemes(gender);
CREATE INDEX idx_ages   ON schemes(min_age, max_age);
CREATE INDEX idx_hash   ON schemes(content_hash);
"""

COLS = ["scheme_id", "name", "state", "category", "gender", "min_age", "max_age", "max_income",
        "short_description", "tags", "description_text", "eligibility_text", "benefits_text",
        "documents_text", "how_to_apply", "application_mode", "status", "near_dup_of",
        "official_link", "date_scraped", "content_hash"]

def val(v):
    return None if v is None or v != v else v          # None / NaN -> NULL

rows = json.load(open(SRC, encoding="utf-8"))
con = sqlite3.connect(DB)
con.executescript(SCHEMA)
con.executemany(
    f"INSERT OR REPLACE INTO schemes ({','.join(COLS)}) VALUES ({','.join('?' * len(COLS))})",
    [[val(r.get(c)) for c in COLS] for r in rows],
)
con.commit()

print("Rows in table:", con.execute("SELECT COUNT(*) FROM schemes").fetchone()[0])
print("By state (top 5):", con.execute(
    "SELECT state, COUNT(*) n FROM schemes GROUP BY state ORDER BY n DESC LIMIT 5").fetchall())

# test: 30-year-old woman in Puducherry
test = con.execute("""
    SELECT scheme_id, name FROM schemes
    WHERE state IN ('Puducherry','Central')
      AND gender IN ('any','female')
      AND (min_age IS NULL OR min_age <= 30)
      AND (max_age IS NULL OR max_age >= 30)
    LIMIT 5""").fetchall()
print("Sample filter result:", test)
con.close()