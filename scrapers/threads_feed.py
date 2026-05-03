"""
Threads For You feed → filter Thai posts → random 10
Usage: ./run scrapers/threads_feed.py
       ./run scrapers/threads_feed.py --limit 20 --scroll 15
"""

import json
import re
import random
import argparse
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright

COOKIES_FILE = Path(__file__).parent / "cookies.json"
SAME_SITE = {"strict": "Strict", "lax": "Lax", "none": "None",
             "no_restriction": "None", "unspecified": "Lax"}


def load_cookies(raw: list[dict]) -> list[dict]:
    result = []
    for c in raw:
        ss = SAME_SITE.get((c.get("sameSite") or "").lower(), "Lax")
        cookie = {"name": c["name"], "value": c["value"], "domain": c["domain"],
                  "path": c.get("path", "/"), "httpOnly": c.get("httpOnly", False),
                  "secure": c.get("secure", False), "sameSite": ss}
        if c.get("expirationDate"):
            cookie["expires"] = int(c["expirationDate"])
        result.append(cookie)
    return result


def is_thai(text: str) -> bool:
    return bool(re.search(r"[฀-๿]", text))


def parse_post(post: dict) -> dict | None:
    fragments = (
        post.get("text_post_app_info", {})
        .get("text_fragments", {})
        .get("fragments", [])
    )
    text = "".join(
        f.get("plaintext", "") or
        "@" + (f.get("mention_fragment") or {}).get("mentioned_user", {}).get("username", "")
        for f in fragments
    ).strip()
    if not text:
        return None
    code = post.get("code", "")
    user = post.get("user", {}).get("username", "")
    return {
        "username": user,
        "text": text[:500],
        "taken_at": post.get("taken_at", 0),
        "url": f"https://www.threads.com/@{user}/post/{code}",
        "scraped_at": datetime.now().isoformat(),
    }


def find_thread_items(obj) -> list[dict]:
    """Recursively find all thread_items in any nested JSON structure"""
    results = []
    if isinstance(obj, dict):
        if "thread_items" in obj:
            for item in obj["thread_items"]:
                post = item.get("post", {})
                if post:
                    parsed = parse_post(post)
                    if parsed:
                        results.append(parsed)
        for v in obj.values():
            results.extend(find_thread_items(v))
    elif isinstance(obj, list):
        for item in obj:
            results.extend(find_thread_items(item))
    return results


def extract_from_graphql(data: dict) -> list[dict]:
    return find_thread_items(data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--scroll", type=int, default=15)
    args = parser.parse_args()

    if not COOKIES_FILE.exists():
        print(f"ERROR: {COOKIES_FILE} not found")
        return

    cookies = load_cookies(json.loads(COOKIES_FILE.read_text()))
    print(f"Loaded {len(cookies)} cookies")

    all_posts = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
        )
        context.add_cookies(cookies)
        page = context.new_page()

        # intercept GraphQL responses
        def handle_response(response):
            if "graphql" not in response.url:
                return
            try:
                data = response.json()
                posts = extract_from_graphql(data)
                if posts:
                    all_posts.extend(posts)
            except Exception:
                pass

        page.on("response", handle_response)

        print("Loading For You feed...")
        page.goto("https://www.threads.com/", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)

        print(f"Scrolling {args.scroll} rounds...")
        for i in range(args.scroll):
            page.keyboard.press("End")
            page.wait_for_timeout(1500)
            if (i + 1) % 5 == 0:
                thai_so_far = [p for p in all_posts if is_thai(p["text"])]
                print(f"  round {i+1}: {len(all_posts)} posts, {len(thai_so_far)} Thai")
                if len(thai_so_far) >= args.limit * 3:
                    break

        browser.close()

    # dedupe
    seen, unique = set(), []
    for p in all_posts:
        if p["url"] not in seen:
            seen.add(p["url"])
            unique.append(p)

    thai_posts = [p for p in unique if is_thai(p["text"])]

    print(f"\nTotal posts: {len(unique)}")
    print(f"Thai posts:  {len(thai_posts)}")

    if not thai_posts:
        print("No Thai posts found — session expired? Re-export cookies")
        return

    selected = random.sample(thai_posts, min(args.limit, len(thai_posts)))

    output = Path("output/thai_feed.json")
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(selected, ensure_ascii=False, indent=2))

    print(f"\nSaved {len(selected)} posts → {output}\n")
    for i, p in enumerate(selected, 1):
        dt = datetime.fromtimestamp(p["taken_at"]).strftime("%H:%M") if p["taken_at"] else "?"
        print(f"[{i}] @{p['username']} ({dt})")
        print(f"     {p['text'][:100]}")
        print()


if __name__ == "__main__":
    main()
