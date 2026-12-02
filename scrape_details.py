import json, os, sys, time, random
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.edge.options import Options as EdgeOptions

HEADINGS = {"details", "benefits", "eligibility", "application process",
            "documents required", "frequently asked questions",
            "sources and references", "sources and reference"}
FIELDS = {"details": "details", "benefits": "benefits",
          "eligibility": "eligibility", "application process": "application_process"}

def pause(a, b):
    time.sleep(random.uniform(a, b))

def build_driver(browser, headless):
    Opt, Drv = (EdgeOptions, webdriver.Edge) if browser == "edge" else (ChromeOptions, webdriver.Chrome)
    o = Opt()
    o.add_argument("--window-size=1366,900")
    o.add_argument("--disable-blink-features=AutomationControlled")
    if headless:
        o.add_argument("--headless=new")
    return Drv(options=o)

def extract(driver, url):
    driver.get(url)
    try:
        WebDriverWait(driver, 20).until(EC.presence_of_element_located((By.TAG_NAME, "h1")))
    except Exception:
        return {}
    pause(2.5, 4)
    for y in range(0, 4000, 500):
        driver.execute_script(f"window.scrollTo(0, {y});")
        pause(0.2, 0.5)
    lines = [l.strip() for l in driver.find_element(By.TAG_NAME, "body").text.splitlines() if l.strip()]
    out, cur = {}, None
    for line in lines:
        key = line.lower()
        if key in HEADINGS:
            cur = FIELDS.get(key)           # None for docs/FAQs/sources -> ignored
            if cur:
                out.setdefault(cur, [])
        elif cur:
            out[cur].append(line)
    return {k: "\n".join(v) for k, v in out.items()}

def part_path(src, worker):
    return src.replace(".json", f".part_{worker}.jsonl")

def load_done(src):
    done = {}
    d, base = os.path.dirname(src) or ".", os.path.basename(src).replace(".json", ".part_")
    for f in os.listdir(d):
        if f.startswith(base) and f.endswith(".jsonl"):
            for line in open(os.path.join(d, f), encoding="utf-8"):
                try:
                    r = json.loads(line)
                    done[r["link"]] = r["fields"]
                except Exception:
                    pass
    return done

def merge(src):
    data = json.load(open(src, encoding="utf-8"))
    done = load_done(src)
    n = 0
    for rec in data:
        if rec["link"] in done:
            rec.update(done[rec["link"]])
            n += 1
    json.dump(data, open(src, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print(f"Merged {n}/{len(data)} records into {src}")

def run(src, browser, worker, total, headless):
    data = json.load(open(src, encoding="utf-8"))
    done = load_done(src)
    mine = [r for i, r in enumerate(data) if i % total == worker]          # this worker's share
    todo = [r for r in mine if r["link"] not in done and "details" not in r]
    print(f"[{browser} / worker {worker+1} of {total}] {len(mine)} assigned, {len(todo)} to do")

    driver = build_driver(browser, headless)
    fails_in_row = 0
    try:
        for i, rec in enumerate(todo, 1):
            try:
                fields = extract(driver, rec["link"])
                if "details" not in fields:
                    pause(8, 12)
                    fields = extract(driver, rec["link"])
                if "details" not in fields:
                    raise ValueError("page content not found")
                for k in FIELDS.values():
                    fields.setdefault(k, "")
                with open(part_path(src, worker), "a", encoding="utf-8") as f:
                    f.write(json.dumps({"link": rec["link"], "fields": fields}, ensure_ascii=False) + "\n")
                fails_in_row = 0
                print(f"[{i}/{len(todo)}] {rec['title'][:60]}")
            except Exception as e:
                fails_in_row += 1
                open("failed.txt", "a", encoding="utf-8").write(f"{rec['link']}\t{e}\n")
                print(f"[{i}/{len(todo)}] FAILED {rec['link']} ({e})")
                if fails_in_row >= 5:
                    print("5 failures in a row. Stopping, rerun later to resume.")
                    break
                pause(15, 30)
            pause(2, 4)
            if i % 25 == 0:
                print("  short break...")
                pause(20, 40)
    finally:
        driver.quit()

if __name__ == "__main__":
    usage = ("Usage:\n"
             "  python scrape_details.py run   <file.json> <chrome|edge> <worker 1-N> <total N> [headless]\n"
             "  python scrape_details.py merge <file.json>")
    if len(sys.argv) < 3:
        print(usage); sys.exit(1)
    if sys.argv[1] == "merge":
        merge(sys.argv[2])
    elif sys.argv[1] == "run" and len(sys.argv) >= 6:
        run(sys.argv[2], sys.argv[3].lower(), int(sys.argv[4]) - 1, int(sys.argv[5]),
            "headless" in sys.argv[6:])
    else:
        print(usage)