# Pakistani Jobs Aggregator

A Python web scraper that collects job listings from **Rozee.pk** and
**Mustakbil.com**, cleans the data, stores it in SQLite (deduped by URL),
and exports it to CSV and JSON. Includes a filter function and a
24-hour scheduler.

## Features

- Scrapes 2 sites: Rozee.pk and Mustakbil.com, 5+ pages each (100+ listings)
- Extracts: title, company, location, salary, job type, posted date, URL, description snippet
- Anti-bot measures: rotates 5 real browser User-Agents, random 1–3s delay between
  requests (`random.uniform`), retries failed requests up to 3 times with
  exponential backoff
- Data cleaning: whitespace stripped, salary standardized to `PKR X - Y / period`,
  relative dates ("2 days ago") converted to ISO dates
- Exports to CSV, JSON, and SQLite (`jobs` table)
- `filter_jobs(keyword=None, location=None, min_salary=None)` queries SQLite directly
- `scheduler.py` re-runs the scrape every 24 hours and only inserts **new**
  jobs (uniqueness enforced by a `UNIQUE` constraint on the `url` column)

## Project layout

```
pk-jobs-aggregator/
├── config.py              # user agents, timing, site URLs, file paths
├── utils.py                # HTTP session/retry logic, text/salary/date cleaning
├── db.py                    # SQLite schema, insert (dedup), filter_jobs
├── export.py                # CSV / JSON export
├── main.py                   # CLI entry point (scrape or filter)
├── scheduler.py               # runs main.py's scrape cycle every 24h
├── scrapers/
│   ├── base_scraper.py         # shared pagination/cleaning/retry loop
│   ├── rozee_scraper.py          # Rozee.pk selectors + fallback parser
│   └── mustakbil_scraper.py       # Mustakbil.com selectors + fallback parser
├── tests/test_project.py            # offline unit tests (no live requests)
├── data/                              # jobs.db / jobs.csv / jobs.json / scraper.log (git-ignored)
└── requirements.txt
```

## Setup

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

Run one full scrape (default keyword `"jobs"`, 5 pages per site):

```bash
python main.py
```

Scrape a specific keyword with more pages:

```bash
python main.py --keyword "software engineer" --pages 8
```

This writes/updates `data/jobs.db`, `data/jobs.csv`, and `data/jobs.json`.

### Filtering

```bash
python main.py --filter --keyword python --location Lahore --min-salary 50000
```

Or from your own code:

```python
from db import init_db, filter_jobs

init_db()
results = filter_jobs(keyword="developer", location="Karachi", min_salary=80000)
for job in results:
    print(job["title"], job["company"], job["salary"], job["url"])
```

`min_salary` compares against the lowest number found in the standardized
salary string; jobs with "Not Disclosed"/unparsable salaries are excluded
when `min_salary` is set, since they can't be verified against it.

### Scheduling (every 24 hours)

```bash
python scheduler.py
# or a custom interval / keyword:
python scheduler.py --keyword remote --pages 6 --interval-hours 24
```

This runs one scrape immediately, then repeats every 24 hours for as long
as the process stays alive. Each run only **inserts new listings** — jobs
already in the database (matched by URL) are skipped and counted as
duplicates in the log (`data/scraper.log`). For unattended production use,
run this under `systemd`, a Docker container, `pm2`, or `tmux`/`screen`
rather than a bare terminal.

## How the scrapers stay robust

Job sites change their HTML fairly often, which breaks scrapers that hard-code
a single CSS selector. Each scraper here uses a two-tier approach:

1. **Primary pass** — a documented set of CSS selectors likely to match the
   site's job-card layout (see `ROZEE_CARD_SELECTORS` /
   `MUSTAKBIL_CARD_SELECTORS` and the corresponding `*_FIELD_SELECTORS` dicts
   at the top of each scraper file).
2. **Fallback pass** — if the primary selectors find nothing, a heuristic
   scan finds anchor tags that link to job detail pages and reconstructs
   the other fields from the surrounding text block. This keeps the pipeline
   running (with reduced field completeness) instead of silently returning
   zero results.

### Updating selectors after a site redesign

If a run logs `"No jobs found on page 1"` for a site:

1. Open the site's search page in a browser, right-click a job card → **Inspect**.
2. Note the CSS class/tag wrapping one listing, and the class/tag for each
   field (title link, company, location, salary, date).
3. Update the relevant `*_CARD_SELECTORS` / `*_FIELD_SELECTORS` list at the
   top of `scrapers/rozee_scraper.py` or `scrapers/mustakbil_scraper.py` —
   put your new selector first in the list. No other code needs to change.
4. Re-run `python main.py --pages 1` to confirm it's picking up listings again.

## Anti-bot measures implemented

- **User-Agent rotation**: `config.USER_AGENTS` holds 5 current desktop
  browser strings (Chrome/Windows, Chrome/macOS, Firefox/Windows,
  Safari/macOS, Edge/Windows); `utils.random_headers()` picks one per request.
- **Randomized delay**: `utils.polite_sleep()` sleeps `random.uniform(1, 3)`
  seconds between page requests.
- **Retry logic**: `utils.fetch_url()` retries up to 3 times on request
  errors or 403/429/5xx responses, with exponential backoff between attempts.

Even with these measures, sites can still detect and block scraping (via
JS challenges, CAPTCHAs, IP-based rate limiting, etc.). This project is
built for educational/personal use — check each site's `robots.txt` and
Terms of Service before running it against production traffic, keep request
volume modest, and consider reaching out for API access if you need this
at scale.

## Database schema

```sql
CREATE TABLE jobs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source          TEXT NOT NULL,
    title           TEXT NOT NULL,
    company         TEXT,
    location        TEXT,
    salary          TEXT,
    job_type        TEXT,
    posted_date     TEXT,
    url             TEXT NOT NULL UNIQUE,   -- dedup key
    description     TEXT,
    scraped_at      TEXT DEFAULT (datetime('now'))
);
```

## Tests

Offline tests (no live network calls) cover cleaning utilities, DB
insert/dedup, `filter_jobs`, and both scraper parsing paths:

```bash
python tests/test_project.py
# or, if pytest is installed:
python -m pytest tests/ -v
```

## Notes / limitations

- Salary parsing standardizes common patterns (`PKR X - Y`, `Rs. X to Y`,
  `X/month`) but very unusual formats fall back to `"Not Disclosed"`.
- `posted_date` conversion handles "today/yesterday/N days|weeks|months|years
  ago" and a few absolute formats; anything else is kept as cleaned original
  text rather than guessed.
- Network access to third-party sites depends on your own environment/firewall
  — this repo has no special bypass for CAPTCHAs or JS-rendered anti-bot
  challenges.

## License

MIT — use, modify, and share freely.
