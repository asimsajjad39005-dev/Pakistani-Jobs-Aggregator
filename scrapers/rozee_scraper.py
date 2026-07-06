"""
Scraper for Rozee.pk search results.

Rozee (like most job boards) tweaks its markup periodically, so this module
uses a two-tier strategy:

  1. PRIMARY: a set of known/likely CSS selectors for the job-card layout.
  2. FALLBACK: a heuristic pass that finds anchor tags pointing at job detail
     pages (URLs containing "/job/" or "/jobs/") and reconstructs the other
     fields from the surrounding card text. This keeps the scraper working
     (in a degraded but non-crashing way) even after markup changes, and
     avoids a brittle "hope the selector is still right" single point of failure.

If Rozee changes its HTML and PRIMARY selectors stop matching, check the
current markup with your browser's dev tools (Inspect Element on a job
card) and update ROZEE_SELECTORS below - the rest of the scraper doesn't
need to change.
"""

import re

from bs4 import BeautifulSoup

from config import ROZEE_BASE_URL, ROZEE_SEARCH_PATH
from scrapers.base_scraper import BaseScraper

# Candidate selectors, tried in order, for a single job "card" container.
ROZEE_CARD_SELECTORS = [
    "div.job",
    "li.job",
    "div.jobsearch-listing",
    "div[id^='jobbox_']",
    "div.job-listing-item",
]

ROZEE_FIELD_SELECTORS = {
    "title": ["h3.s-18 a", "h3 a.title", ".job-title a", "h3 a"],
    "company": [".cname a", ".job-company a", ".company-name", "h4 a"],
    "location": [".jloc", ".job-location", ".location", "span.city"],
    "salary": [".salary", ".job-salary", "span.sal"],
    "job_type": [".job-type", ".ttip", "span.type"],
    "posted_date": [".tm", ".posted-date", "span.date", "time"],
    "description": [".jbody", ".job-description", "p.desc"],
}


class RozeeScraper(BaseScraper):
    source_name = "Rozee.pk"
    base_url = ROZEE_BASE_URL

    def build_page_url(self, keyword: str, page: int) -> str:
        # Rozee paginates in blocks of ~20 via `fpn` (from position number).
        from_position = (page - 1) * 20
        path = ROZEE_SEARCH_PATH.format(
            keyword=keyword.replace(" ", "+"), page=from_position
        )
        return f"{self.base_url}{path}"

    def _text_from_candidates(self, card, selectors) -> str:
        for sel in selectors:
            el = card.select_one(sel)
            if el:
                return el.get_text(" ", strip=True)
        return ""

    def _parse_with_primary_selectors(self, soup: BeautifulSoup) -> list[dict]:
        cards = []
        for sel in ROZEE_CARD_SELECTORS:
            found = soup.select(sel)
            if found:
                cards = found
                break

        jobs = []
        for card in cards:
            link_el = None
            for sel in ROZEE_FIELD_SELECTORS["title"]:
                link_el = card.select_one(sel)
                if link_el:
                    break

            url = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                url = href if href.startswith("http") else f"{self.base_url}{href}"

            title = link_el.get_text(" ", strip=True) if link_el else ""

            if not (title and url):
                continue

            jobs.append({
                "title": title,
                "url": url,
                "company": self._text_from_candidates(card, ROZEE_FIELD_SELECTORS["company"]),
                "location": self._text_from_candidates(card, ROZEE_FIELD_SELECTORS["location"]),
                "salary": self._text_from_candidates(card, ROZEE_FIELD_SELECTORS["salary"]),
                "job_type": self._text_from_candidates(card, ROZEE_FIELD_SELECTORS["job_type"]),
                "posted_date": self._text_from_candidates(card, ROZEE_FIELD_SELECTORS["posted_date"]),
                "description": self._text_from_candidates(card, ROZEE_FIELD_SELECTORS["description"]),
            })
        return jobs

    def _parse_with_heuristic_fallback(self, soup: BeautifulSoup) -> list[dict]:
        """
        Generic fallback: locate anchors linking to job detail pages, then pull
        company/location/date/snippet from that anchor's containing block.
        Less precise than the primary selectors, but resilient to markup drift.
        """
        jobs = []
        seen_urls = set()

        job_link_pattern = re.compile(r"/job/(?!jsearch)|/jobs/\d|/job-\d", re.I)

        for a in soup.find_all("a", href=True):
            href = a["href"]
            if not job_link_pattern.search(href):
                continue

            title = a.get_text(" ", strip=True)
            if len(title) < 4:
                continue

            url = href if href.startswith("http") else f"{self.base_url}{href}"
            if url in seen_urls:
                continue
            seen_urls.add(url)

            # Walk up to a reasonably-sized container to scrape surrounding text
            container = a
            for _ in range(4):
                if container.parent:
                    container = container.parent
                if container.get_text(strip=True) and len(container.get_text(strip=True)) > 60:
                    break

            block_text = container.get_text(" | ", strip=True)
            parts = [p.strip() for p in block_text.split("|") if p.strip()]

            company = parts[1] if len(parts) > 1 else ""
            location = next((p for p in parts if self._looks_like_location(p)), "")
            date_text = next((p for p in parts if self._looks_like_date(p)), "")

            jobs.append({
                "title": title,
                "url": url,
                "company": company,
                "location": location,
                "salary": "",
                "job_type": "",
                "posted_date": date_text,
                "description": " ".join(parts[2:6]) if len(parts) > 2 else "",
            })

        return jobs

    @staticmethod
    def _looks_like_location(text: str) -> bool:
        pk_cities = {
            "karachi", "lahore", "islamabad", "rawalpindi", "faisalabad",
            "multan", "peshawar", "quetta", "sialkot", "gujranwala",
            "hyderabad", "remote",
        }
        return any(city in text.lower() for city in pk_cities)

    @staticmethod
    def _looks_like_date(text: str) -> bool:
        return bool(re.search(r"ago|today|yesterday|\d{4}", text.lower()))

    def parse_listing_page(self, soup: BeautifulSoup) -> list[dict]:
        jobs = self._parse_with_primary_selectors(soup)
        if jobs:
            return jobs
        return self._parse_with_heuristic_fallback(soup)
