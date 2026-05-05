"""
Threads For You feed → filter Thai posts → random 10
Usage: ./run scrapers/threads_feed.py
       ./run scrapers/threads_feed.py --limit 20 --scroll 15
       ./run scrapers/threads_feed.py --comments
       ./run scrapers/threads_feed.py --comments --max-comments 10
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


_raw_posts: list[dict] = []  # collects raw post dicts when --raw is set


def parse_post(post: dict, collect_raw: bool = False) -> dict | None:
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
    app_info = post.get("text_post_app_info", {})
    parsed = {
        "username": user,
        "text": text[:500],
        "taken_at": post.get("taken_at", 0),
        "url": f"https://www.threads.com/@{user}/post/{code}",
        "scraped_at": datetime.now().isoformat(),
        "like_count": post.get("like_count"),
        "reply_count": app_info.get("direct_reply_count"),
        "repost_count": app_info.get("repost_count"),
        "quote_count": app_info.get("quote_count"),
        "has_media": bool(post.get("image_versions2") or post.get("video_versions")),
    }
    if collect_raw and is_thai(text) and len(_raw_posts) < 3:
        _raw_posts.append(post)
    return parsed


def parse_comment(post: dict) -> dict | None:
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
    return {
        "username": post.get("user", {}).get("username", ""),
        "text": text[:300],
        "taken_at": post.get("taken_at", 0),
        "like_count": post.get("like_count"),
    }


def find_thread_items(obj, collect_raw: bool = False) -> list[dict]:
    """Recursively find all thread_items in any nested JSON structure"""
    results = []
    if isinstance(obj, dict):
        if "thread_items" in obj:
            for item in obj["thread_items"]:
                post = item.get("post", {})
                if post:
                    parsed = parse_post(post, collect_raw=collect_raw)
                    if parsed:
                        results.append(parsed)
        for v in obj.values():
            results.extend(find_thread_items(v, collect_raw=collect_raw))
    elif isinstance(obj, list):
        for item in obj:
            results.extend(find_thread_items(item, collect_raw=collect_raw))
    return results


def extract_from_graphql(data: dict, collect_raw: bool = False) -> list[dict]:
    return find_thread_items(data, collect_raw=collect_raw)


def fetch_comments(page, post_url: str, post_code: str, max_comments: int) -> list[dict]:
    collected: list[dict] = []

    def handle(response):
        if "graphql" not in response.url:
            return
        try:
            data = response.json()
            _collect_replies(data, post_code, collected)
        except Exception:
            pass

    page.on("response", handle)
    page.goto(post_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(2500)
    page.remove_listener("response", handle)

    return collected[:max_comments]


def _collect_replies(obj, main_code: str, results: list[dict]) -> None:
    """Walk JSON and collect thread_items that are NOT the main post."""
    if isinstance(obj, dict):
        if "thread_items" in obj:
            for item in obj["thread_items"]:
                post = item.get("post", {})
                if post and post.get("code") != main_code:
                    parsed = parse_comment(post)
                    if parsed:
                        results.append(parsed)
        for v in obj.values():
            _collect_replies(v, main_code, results)
    elif isinstance(obj, list):
        for item in obj:
            _collect_replies(item, main_code, results)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--scroll", type=int, default=15)
    parser.add_argument("--raw", action="store_true",
                        help="dump raw JSON of first 3 Thai posts to output/raw_sample.json")
    parser.add_argument("--comments", action="store_true",
                        help="fetch comments for each selected post")
    parser.add_argument("--max-comments", type=int, default=5,
                        dest="max_comments")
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
                posts = extract_from_graphql(data, collect_raw=args.raw)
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

        # dedupe before fetching comments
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
            browser.close()
            return

        selected = random.sample(thai_posts, min(args.limit, len(thai_posts)))

        if args.comments:
            print(f"\nFetching comments (max {args.max_comments} per post)...")
            for i, post in enumerate(selected, 1):
                code = post["url"].split("/post/")[-1]
                print(f"  [{i}/{len(selected)}] {post['url']}")
                post["comments"] = fetch_comments(page, post["url"], code, args.max_comments)
                print(f"           → {len(post['comments'])} comments")

        browser.close()

    output = Path("output/thai_feed.json")
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(selected, ensure_ascii=False, indent=2))

    if args.raw and _raw_posts:
        raw_out = Path("output/raw_sample.json")
        raw_out.write_text(json.dumps(_raw_posts, ensure_ascii=False, indent=2))
        print(f"Raw sample ({len(_raw_posts)} posts) → {raw_out}")

    print(f"\nSaved {len(selected)} posts → {output}\n")
    for i, p in enumerate(selected, 1):
        dt = datetime.fromtimestamp(p["taken_at"]).strftime("%H:%M") if p["taken_at"] else "?"
        print(f"[{i}] @{p['username']} ({dt})")
        print(f"     {p['text'][:100]}")
        if args.comments and p.get("comments"):
            for c in p["comments"]:
                print(f"       ↳ @{c['username']}: {c['text'][:80]}")
        print()


if __name__ == "__main__":
    main()
