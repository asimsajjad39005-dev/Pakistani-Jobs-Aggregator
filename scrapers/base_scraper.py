"""
Shared base class for site scrapers.

Each site scraper subclasses BaseScraper and implements:
    - build_page_url(keyword, page) -> str
    - parse_listing_page(soup, base_url) -> list[dict]  (raw job dicts)

BaseScraper takes care of: session setup, fetching with retries,
polite delays between requests, pagination loop, and cleaning/
standardizing the fields every scraper returns (via clean_job()).
"""

import abc

import requests
from bs4 import BeautifulSoup

from config import PAGES_PER_SITE
from utils import fetch_url, polite_sleep, clean_text, standardize_salary, \
    normalize_job_type, relative_to_date, logger


class BaseScraper(abc.ABC):
    source_name = "unknown"
    base_url = ""

    def __init__(self):
        self.session = requests.Session()

    @abc.abstractmethod
    def build_page_url(self, keyword: str, page: int) -> str:
        """Return the full URL for a given search keyword + page number."""

    @abc.abstractmethod
    def parse_listing_page(self, soup: BeautifulSoup) -> list[dict]:
        """
        Parse one listing page's soup into a list of raw job dicts with keys:
        title, company, location, salary, job_type, posted_date, url, description
        (any field may be None/'' if not present on the card - cleaning happens
        centrally in clean_job()).
        """

    def clean_job(self, raw: dict) -> dict:
        return {
            "source": self.source_name,
            "title": clean_text(raw.get("title")) or "Not Specified",
            "company": clean_text(raw.get("company")) or "Not Specified",
            "location": clean_text(raw.get("location")) or "Not Specified",
            "salary": standardize_salary(raw.get("salary")),
            "job_type": normalize_job_type(raw.get("job_type")),
            "posted_date": relative_to_date(raw.get("posted_date")),
            "url": clean_text(raw.get("url")),
            "description": clean_text(raw.get("description"))[:500],
        }

    def scrape(self, keyword: str = "jobs", pages: int = PAGES_PER_SITE) -> list[dict]:
        """Loop over `pages` pages of search results and return cleaned job dicts."""
        all_jobs = []

        for page in range(1, pages + 1):
            url = self.build_page_url(keyword, page)
            logger.info("[%s] Fetching page %d: %s", self.source_name, page, url)

            response = fetch_url(url, session=self.session)
            if response is None:
                logger.warning(
                    "[%s] Skipping page %d - request failed after retries",
                    self.source_name, page,
                )
                polite_sleep()
                continue

            soup = BeautifulSoup(response.text, "lxml")
            try:
                raw_jobs = self.parse_listing_page(soup)
            except Exception as exc:  # defensive: a selector mismatch shouldn't crash the run
                logger.error(
                    "[%s] Failed to parse page %d (site markup may have changed): %s",
                    self.source_name, page, exc,
                )
                raw_jobs = []

            if not raw_jobs:
                logger.warning(
                    "[%s] No jobs found on page %d - stopping pagination for this run. "
                    "If this happens on page 1, the site's HTML/selectors likely changed; "
                    "see README 'Updating selectors'.",
                    self.source_name, page,
                )
                break

            cleaned = [self.clean_job(j) for j in raw_jobs if j.get("url")]
            # de-dupe within this batch (same job can appear twice on a page in some layouts)
            seen = {j["url"] for j in all_jobs}
            cleaned = [j for j in cleaned if j["url"] not in seen]
            all_jobs.extend(cleaned)

            logger.info(
                "[%s] Page %d -> %d jobs (running total: %d)",
                self.source_name, page, len(cleaned), len(all_jobs),
            )

            polite_sleep()

        return all_jobs
