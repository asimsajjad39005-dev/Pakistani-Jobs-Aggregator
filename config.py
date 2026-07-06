"""
Central configuration: user agents, request settings, site targets, DB/export paths.
Keeping selectors and site quirks here (and in each scraper module) means
you only need to touch one place when a site changes its HTML.
"""

import os

# ---------------------------------------------------------------------------
# Anti-bot: rotate between real, current desktop browser User-Agent strings.
# ---------------------------------------------------------------------------
USER_AGENTS = [
    # Chrome on Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    # Chrome on macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    # Firefox on Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 "
    "Firefox/126.0",
    # Safari on macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    # Edge on Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36 Edg/125.0.0.0",
]

# ---------------------------------------------------------------------------
# Request behaviour
# ---------------------------------------------------------------------------
MIN_SLEEP = 1.0          # seconds, minimum delay between requests
MAX_SLEEP = 3.0          # seconds, maximum delay between requests
MAX_RETRIES = 3          # retry attempts per request
REQUEST_TIMEOUT = 15     # seconds
BACKOFF_BASE = 2         # exponential backoff base (seconds) between retries

# ---------------------------------------------------------------------------
# Scraping scope
# ---------------------------------------------------------------------------
PAGES_PER_SITE = 5       # minimum pages required per site
SEARCH_KEYWORD = "jobs"  # default keyword/category used when none is supplied

# ---------------------------------------------------------------------------
# Site targets
# ---------------------------------------------------------------------------
ROZEE_BASE_URL = "https://www.rozee.pk"
ROZEE_SEARCH_PATH = "/job/jsearch/q/{keyword}/fpn/{page}"  # fpn = from-page-number

MUSTAKBIL_BASE_URL = "https://www.mustakbil.com"
MUSTAKBIL_SEARCH_PATH = "/jobs/search?q={keyword}&page={page}"

# ---------------------------------------------------------------------------
# Storage paths
# ---------------------------------------------------------------------------
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DB_PATH = os.path.join(DATA_DIR, "jobs.db")
CSV_PATH = os.path.join(DATA_DIR, "jobs.csv")
JSON_PATH = os.path.join(DATA_DIR, "jobs.json")
LOG_PATH = os.path.join(DATA_DIR, "scraper.log")

os.makedirs(DATA_DIR, exist_ok=True)
