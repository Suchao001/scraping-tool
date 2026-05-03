"""
Threads public profile scraper — today's posts, random 10
Usage: ./run thread_scraping.py
       ./run thread_scraping.py --user zuck --limit 10
"""

import json
import re
import random
import argparse
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright


def extract_posts_from_html(html: str) -> list[dict]:
    """Parse Threads JSON embedded in <script> tags."""
    posts = []
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, re.DOTALL)

    for script in scripts:
        if "thread_items" not in script:
            continue
        try:
            data = json.loads(script)
            edges = (
                data.get("require", [[]])[0][3][0]
                .get("__bbox", {})
                .get("require", [[]])[0][3][1]
                .get("__bbox", {})
                .get("result", {})
                .get("data", {})
                .get("mediaData", {})
                .get("edges", [])
            )
            for edge in edges:
                for item in edge.get("node", {}).get("thread_items", []):
                    post = item.get("post", {})
                    if not post:
                        continue

                    # build text from fragments
                    fragments = (
                        post.get("text_post_app_info", {})
                        .get("text_fragments", {})
                        .get("fragments", [])
                    )
                    text = "".join(
                        f.get("plaintext", "") or
                        ("@" + (f.get("mention_fragment") or {}).get("mentioned_user", {}).get("username", ""))
                        for f in fragments
                    ).strip()

                    taken_at = post.get("taken_at", 0)  # unix timestamp
                    code = post.get("code", "")
                    username = post.get("user", {}).get("username", "")

                    posts.append({
                        "username": username,
                        "text": text[:500],
                        "taken_at": taken_at,
                        "url": f"https://www.threads.net/@{username}/post/{code}" if code else "",
                        "scraped_at": datetime.now().isoformat(),
                    })
        except Exception:
            continue

    return posts


def is_today_utc(taken_at: int) -> bool:
    now = datetime.now(timezone.utc)
    post_dt = datetime.fromtimestamp(taken_at, tz=timezone.utc)
    return post_dt.date() == now.date()


def scrape_threads(username: str, limit: int = 10) -> list[dict]:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
        )
        page = context.new_page()

        url = f"https://www.threads.net/@{username}"
        print(f"Opening {url} ...")
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)

        # scroll to load more posts
        for _ in range(8):
            page.keyboard.press("End")
            page.wait_for_timeout(1200)

        html = page.content()
        browser.close()

    all_posts = extract_posts_from_html(html)
    # sort newest first
    all_posts.sort(key=lambda p: p["taken_at"], reverse=True)
    print(f"Found {len(all_posts)} total posts")

    today_posts = [p for p in all_posts if is_today_utc(p["taken_at"])]
    print(f"Posts from today (UTC): {len(today_posts)}")

    if today_posts:
        selected = random.sample(today_posts, min(limit, len(today_posts)))
        return selected

    # fallback: return most recent posts
    print(f"No posts today — falling back to {limit} most recent")
    return all_posts[:limit]


def main():
    parser = argparse.ArgumentParser(description="Scrape Threads public profile")
    parser.add_argument("--user", default="zuck", help="Threads username (default: zuck)")
    parser.add_argument("--limit", type=int, default=10, help="Max posts to return")
    args = parser.parse_args()

    print(f"Scraping @{args.user} — today's posts, up to {args.limit} random picks\n")
    posts = scrape_threads(args.user, args.limit)

    output_file = f"threads_{args.user}.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(posts, f, ensure_ascii=False, indent=2)

    print(f"\nSaved {len(posts)} posts → {output_file}")
    for i, p in enumerate(posts, 1):
        ts = datetime.fromtimestamp(p["taken_at"]).strftime("%H:%M")
        print(f"  [{i}] {ts}  {p['text'][:80]}")


if __name__ == "__main__":
    main()
