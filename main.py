"""
Entry point: run one full scrape cycle across all configured sites,
store new jobs in SQLite (deduped by URL), and export CSV + JSON.

Usage:
    python main.py                          # scrape everything, default pages
    python main.py --keyword "developer"    # scrape a specific keyword
    python main.py --pages 8                # scrape 8 pages per site
    python main.py --filter --keyword remote --location Lahore --min-salary 50000
"""

import argparse

from config import PAGES_PER_SITE, SEARCH_KEYWORD
from db import init_db, insert_jobs, filter_jobs
from export import export_all
from scrapers.rozee_scraper import RozeeScraper
from scrapers.mustakbil_scraper import MustakbilScraper
from utils import logger

SCRAPERS = [RozeeScraper, MustakbilScraper]


def run_scrape_cycle(keyword: str = SEARCH_KEYWORD, pages: int = PAGES_PER_SITE) -> None:
    init_db()
    total_new, total_dupe, total_scraped = 0, 0, 0

    for scraper_cls in SCRAPERS:
        scraper = scraper_cls()
        logger.info("=== Starting scrape: %s ===", scraper.source_name)
        jobs = scraper.scrape(keyword=keyword, pages=pages)
        total_scraped += len(jobs)

        if not jobs:
            logger.warning(
                "%s produced 0 listings this run - the site may be blocking "
                "requests or its markup may have changed.", scraper.source_name
            )
            continue

        inserted, duplicates = insert_jobs(jobs)
        total_new += inserted
        total_dupe += duplicates
        logger.info(
            "%s: %d scraped, %d new, %d already in DB",
            scraper.source_name, len(jobs), inserted, duplicates,
        )

    export_all()
    logger.info(
        "=== Cycle complete: %d scraped total, %d new jobs added, %d duplicates skipped ===",
        total_scraped, total_new, total_dupe,
    )


def print_filtered(keyword=None, location=None, min_salary=None):
    results = filter_jobs(keyword=keyword, location=location, min_salary=min_salary)
    print(f"\n{len(results)} matching job(s):\n")
    for job in results:
        print(f"- [{job['source']}] {job['title']} @ {job['company']} "
              f"({job['location']}) - {job['salary']} - {job['url']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pakistani Jobs Aggregator")
    parser.add_argument("--keyword", default=SEARCH_KEYWORD, help="Search keyword/category")
    parser.add_argument("--pages", type=int, default=PAGES_PER_SITE, help="Pages per site")
    parser.add_argument("--filter", action="store_true", help="Only run filter_jobs, no scraping")
    parser.add_argument("--location", default=None, help="Filter by location")
    parser.add_argument("--min-salary", type=float, default=None, help="Filter by minimum salary")
    args = parser.parse_args()

    if args.filter:
        init_db()
        print_filtered(keyword=args.keyword if args.keyword != SEARCH_KEYWORD else None,
                        location=args.location, min_salary=args.min_salary)
    else:
        run_scrape_cycle(keyword=args.keyword, pages=args.pages)
