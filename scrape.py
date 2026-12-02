from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
import pandas as pd
import random
import time
import os

SEARCH_URL = "https://www.myscheme.gov.in/search"


def build_driver():
    options = Options()
    # options.add_argument("--headless=new")
    options.add_argument("--window-size=1366,900")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    )
    return webdriver.Chrome(options=options)


def human_delay(a=2.0, b=5.0):
    time.sleep(random.uniform(a, b))


def human_scroll(driver):
    total = driver.execute_script("return document.body.scrollHeight")
    current = 0
    while current < total:
        step = random.randint(200, 500)
        current += step
        driver.execute_script(f"window.scrollTo(0, {current});")
        time.sleep(random.uniform(0.3, 0.8))


def scrape_myscheme(max_scrolls=30):
    driver = build_driver()
    results = []

    try:
        driver.get(SEARCH_URL)
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.TAG_NAME, "body"))
        )
        human_delay(2, 4)

        # TODO: replace this selector after inspecting a real scheme card element
        # Right-click a scheme card on the page -> Inspect -> find a stable
        # class/id/data-attribute and put it here.
        CARD_SELECTOR = "a[href*='/schemes/']"  # placeholder guess

        seen_links = set()
        scrolls = 0
        stagnant_rounds = 0

        while scrolls < max_scrolls and stagnant_rounds < 3:
            human_scroll(driver)
            human_delay(1.5, 3.0)

            cards = driver.find_elements(By.CSS_SELECTOR, CARD_SELECTOR)
            new_found = 0

            for card in cards:
                href = card.get_attribute("href")
                if not href or href in seen_links:
                    continue
                seen_links.add(href)
                new_found += 1

                title = card.text.strip().split("\n")[0] if card.text else None
                results.append({"title": title, "link": href})

            print(f"Scroll {scrolls+1}: +{new_found} new schemes (total: {len(results)})")

            stagnant_rounds = stagnant_rounds + 1 if new_found == 0 else 0
            scrolls += 1

            pd.DataFrame(results).to_csv("data/myscheme_partial.csv", index=False)
            human_delay(2, 5)

    finally:
        driver.quit()

    return results


if __name__ == "__main__":
    os.makedirs("data", exist_ok=True)
    data = scrape_myscheme()
    df = pd.DataFrame(data)
    df.to_csv("data/myscheme_schemes.csv", index=False)
    print(f"Done! Saved {len(data)} schemes.")