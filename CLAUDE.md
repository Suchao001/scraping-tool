# CLAUDE.md

## Project overview

Playwright-based web scraping tool. Three scrapers, all run via `./run` or `make`.

## Commands

```bash
./run scrapers/hackernews.py              # scrape HN top 10
./run scrapers/threads_profile.py --user zuck
./run scrapers/threads_feed.py            # For You feed, Thai posts only

make hackernews
make threads-profile user=zuck
make threads-feed
```

## Project structure

```
scrapers/
  hackernews.py          # public, no auth
  threads_profile.py     # public profile, no auth
  threads_feed.py        # For You feed, requires cookies.json
  cookies.json           # session cookies (gitignored)
  cookies.json.example   # template
output/                  # JSON results (gitignored)
docs/                    # reference docs
```

## Auth

`threads_feed.py` uses `scrapers/cookies.json` — exported from browser via Cookie-Editor extension.
No username/password. No .env needed.

## Python env

Isolated venv at `.venv/`. The `run` script points to it automatically.
To add packages: `.venv/bin/pip install <package>`

## Output

All scrapers write JSON to `output/`. File names: `thai_feed.json`, `threads_<user>.json`, `output.json`.

## Data extraction

- `hackernews.py` — DOM selectors (`article.athing`)
- `threads_profile.py` — parse JSON embedded in `<script>` tags
- `threads_feed.py` — intercept `graphql/query` responses via `page.on("response", ...)`, then recursive walk to find `thread_items`

Thai language detection uses Unicode range `[฀-๿]`.
