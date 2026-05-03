"""
Playwright 101 — scrape Hacker News top stories → save to output.json
"""

import json
from playwright.sync_api import sync_playwright


def scrape_hackernews():
    results = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        print("Opening Hacker News...")
        page.goto("https://news.ycombinator.com")

        # ดึง top 10 stories
        items = page.query_selector_all(".athing")[:10]

        for item in items:
            rank = item.query_selector(".rank")
            title_el = item.query_selector(".titleline > a")

            if title_el:
                results.append({
                    "rank": rank.inner_text().replace(".", "") if rank else "?",
                    "title": title_el.inner_text(),
                    "url": title_el.get_attribute("href"),
                })

        browser.close()

    # บันทึก output
    with open("output.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"Done! Saved {len(results)} stories to output.json")
    for r in results:
        print(f"  [{r['rank']}] {r['title']}")


if __name__ == "__main__":
    scrape_hackernews()
