hackernews:
	.venv/bin/python3 scrapers/hackernews.py

threads-profile:
	.venv/bin/python3 scrapers/threads_profile.py --user $(user)

threads-feed:
	.venv/bin/python3 scrapers/threads_feed.py
