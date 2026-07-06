"""
Runs the scrape cycle once immediately, then every 24 hours, using the
`schedule` library. Keep this process running (e.g. in a terminal, tmux
session, systemd service, or Docker container) to get continuous updates.

Usage:
    python scheduler.py
    python scheduler.py --keyword "developer" --pages 5
"""

import argparse
import time

import schedule

from config import PAGES_PER_SITE, SEARCH_KEYWORD
from main import run_scrape_cycle
from utils import logger


def job(keyword: str, pages: int):
    logger.info("Scheduled scrape triggered")
    try:
        run_scrape_cycle(keyword=keyword, pages=pages)
    except Exception:
        logger.exception("Scheduled scrape cycle failed")


def main():
    parser = argparse.ArgumentParser(description="Run the scraper on a 24h schedule")
    parser.add_argument("--keyword", default=SEARCH_KEYWORD)
    parser.add_argument("--pages", type=int, default=PAGES_PER_SITE)
    parser.add_argument("--interval-hours", type=float, default=24.0,
                         help="Hours between runs (default 24)")
    args = parser.parse_args()

    # Run once immediately on startup, then on the configured interval.
    job(args.keyword, args.pages)
    schedule.every(args.interval_hours).hours.do(job, keyword=args.keyword, pages=args.pages)

    logger.info("Scheduler started - next run in %.1f hours", args.interval_hours)
    while True:
        schedule.run_pending()
        time.sleep(60)


if __name__ == "__main__":
    main()
