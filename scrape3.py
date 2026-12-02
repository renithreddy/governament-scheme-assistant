from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
import pandas as pd
import time
import os
import urllib.parse
import random, json, sys

BASE_URL = "https://www.india.gov.in/my-government/schemes/search"

CATEGORIES = {
    "1": (12, "Agriculture, Rural & Environment", 100),
    "2": (8,  "Benefits & Social development", 174),
    "3": (16, "Business & Self-employed", 97),
    "4": (1,  "Education & Learning", 145),
    "5": (9,  "Driving & Transport", 16),
    "6": (5,  "Health & Wellness", 34),
    "7": (2,  "Jobs", 49),
}

def pause(a, b):
    time.sleep(random.uniform(a, b))

def human_scroll(driver):
    height = driver.execute_script("return document.body.scrollHeight")
    pos = 0
    while pos < height:
        pos += random.randint(250, 600)
        driver.execute_script(f"window.scrollTo(0, {pos});")
        pause(0.3, 1.0)
    if random.random() < 0.3:  # sometimes scroll back up a bit
        driver.execute_script(f"window.scrollTo(0, {random.randint(0, 400)});")
        pause(0.5, 1.5)

def get_scheme_blocks(driver):
    blocks = driver.find_elements(By.CSS_SELECTOR, "div[class*='search_schemeSectionData']")
    if blocks:
        return blocks
    anchors = driver.find_elements(By.CSS_SELECTOR, "a#schemeTitleLink")
    return [a.find_element(By.XPATH, "./ancestor::div[1]") for a in anchors]

def load_page(driver, url):
    """Open a page; retry once after a long wait if content doesn't load."""
    for attempt in range(2):
        driver.get(url)
        try:
            WebDriverWait(driver, 20).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "a#schemeTitleLink"))
            )
            return True
        except Exception:
            print("  page didn't load, waiting 60s and retrying...")
            time.sleep(60)
    return False

def parse_block(block, category_name):
    def safe(fn):
        try:
            return fn()
        except Exception:
            return None
    title_el = safe(lambda: block.find_element(By.CSS_SELECTOR, "a#schemeTitleLink"))
    if not title_el:
        return None
    tags = safe(lambda: ", ".join(
        t.text.strip() for t in block.find_elements(By.CSS_SELECTOR, "ul#schemeTagsList li span")))
    return {
        "category": category_name,
        "title": title_el.text.strip(),
        "link": title_el.get_attribute("href"),
        "description": safe(lambda: block.find_element(By.TAG_NAME, "p").text.strip()),
        "tags": tags,
    }

def scrape_category(driver, cat_id, cat_name, max_pages):
    slug = cat_name.lower().replace("&", "and").replace(",", "").replace(" ", "_")
    json_path, prog_path = f"data/{slug}.json", f"data/{slug}.progress"

    schemes, start = [], 1
    if os.path.exists(json_path) and os.path.exists(prog_path):
        schemes = json.load(open(json_path, encoding="utf-8"))
        start = int(open(prog_path).read()) + 1
        print(f"Resuming from page {start} ({len(schemes)} schemes already saved)")

    prev_sig = None
    for page in range(start, max_pages + 1):
        params = {"schemeCategory": cat_id, "schemeCategoryName": cat_name, "pagenumber": page}
        url = f"{BASE_URL}?{urllib.parse.urlencode(params)}"

        if not load_page(driver, url):
            print(f"Stopped at page {page} (not loading). Rerun later to resume.")
            break

        pause(1.5, 3.0)          # "reading" the page
        human_scroll(driver)
        blocks = get_scheme_blocks(driver)
        if not blocks:
            print(f"No schemes on page {page}. Stopping.")
            break

        sig = tuple(b.text[:50] for b in blocks)
        if sig == prev_sig:
            print(f"Page {page} repeats previous. Stopping.")
            break
        prev_sig = sig

        for b in blocks:
            item = parse_block(b, cat_name)
            if item:
                schemes.append(item)

        # save after every page
        json.dump(schemes, open(json_path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
        open(prog_path, "w").write(str(page))
        print(f"Page {page}/{max_pages}: total {len(schemes)}")

        pause(3, 7)                          # normal gap between pages
        if page % 10 == 0:
            print("  taking a longer break...")
            pause(25, 50)                    # bigger break every 10 pages

    return schemes
def build_driver():
    options = Options()
    options.add_argument("--window-size=1366,900")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    )
    return webdriver.Chrome(options=options)

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in CATEGORIES:
        print("Usage: python scrape.py <1-7>")
        for k, (_, n, p) in CATEGORIES.items():
            print(f"  {k} = {n} ({p} pages)")
        sys.exit(1)

    cat_id, cat_name, max_pages = CATEGORIES[sys.argv[1]]
    os.makedirs("data", exist_ok=True)
    driver = build_driver()
    try:
        schemes = scrape_category(driver, cat_id, cat_name, max_pages)
    finally:
        driver.quit()

    print(f"\nDone: {len(schemes)} schemes for {cat_name}")