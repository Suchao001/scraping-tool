# scraping-tool

Playwright scraper สำหรับ Hacker News และ Threads — output เป็น JSON

## Requirements

- macOS (Apple Silicon หรือ Intel)
- Python 3.11+
- Homebrew

## Setup

**1. Clone และติดตั้ง dependencies**

```bash
git clone <repo-url>
cd scraping-tool

python3 -m venv .venv
.venv/bin/pip install playwright
.venv/bin/playwright install chromium
```

**2. ตั้งค่า cookies สำหรับ Threads feed**

ติดตั้ง extension [Cookie-Editor](https://chromewebstore.google.com/detail/cookie-editor/hlkenndednhfkekhgcdicdfddnkalmdm) ใน Chrome แล้วทำตามขั้นตอน:

1. เปิด `threads.com` ขณะ login อยู่
2. คลิก Cookie-Editor → **Export** → **Export as JSON**
3. บันทึกไฟล์เป็น `scrapers/cookies.json`

```bash
cp scrapers/cookies.json.example scrapers/cookies.json
# วาง cookies ที่ export มาลงใน scrapers/cookies.json
```

## การใช้งาน

```bash
# Hacker News top 10
./run scrapers/hackernews.py

# Threads public profile
./run scrapers/threads_profile.py --user zuck
./run scrapers/threads_profile.py --user zuck --limit 5

# Threads For You feed (เฉพาะโพสต์ภาษาไทย)
./run scrapers/threads_feed.py
./run scrapers/threads_feed.py --limit 20 --scroll 20
```

หรือใช้ Makefile:

```bash
make hackernews
make threads-profile user=zuck
make threads-feed
```

Output จะบันทึกใน `output/` เป็น JSON

## โครงสร้างโปรเจกต์

```
scraping-tool/
├── run                        # script รัน python ใน venv
├── Makefile
├── scrapers/
│   ├── hackernews.py
│   ├── threads_profile.py
│   ├── threads_feed.py
│   ├── cookies.json           # session cookies (ห้าม commit)
│   └── cookies.json.example   # template
├── output/                    # JSON results (gitignored)
└── docs/
```

## หมายเหตุ

- `cookies.json` หมดอายุเมื่อ session หมด → export ใหม่แล้วแทนไฟล์เดิม
- `threads_feed.py` ดึง For You feed แล้วกรองเฉพาะโพสต์ที่มีตัวอักษรไทย
- `threads_profile.py` ดึง public profile ไม่ต้อง login
