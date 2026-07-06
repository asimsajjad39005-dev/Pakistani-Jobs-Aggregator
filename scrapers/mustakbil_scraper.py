"""
Scraper for Mustakbil.com search results.

Same two-tier strategy as the Rozee scraper (see rozee_scraper.py docstring):
try known CSS selectors first, fall back to a link/text heuristic if the
site's markup has changed. Update MUSTAKBIL_CARD_SELECTORS /
MUSTAKBIL_FIELD_SELECTORS after inspecting the live page if the primary
pass stops finding cards.
"""

import re

from bs4 import BeautifulSoup

from config import MUSTAKBIL_BASE_URL, MUSTAKBIL_SEARCH_PATH
from scrapers.base_scraper import BaseScraper

MUSTAKBIL_CARD_SELECTORS = [
    "div.job-list-item",
    "div.job-item",
    "li.job-result",
    "div.card.job-card",
    "div.search-result-item",
]

MUSTAKBIL_FIELD_SELECTORS = {
    "title": ["h2 a", "h3 a", "a.job-title", ".title a"],
    "company": [".company", ".company-name", ".employer a", "h4"],
    "location": [".location", ".job-location", "span.city"],
    "salary": [".salary", ".job-salary"],
    "job_type": [".job-type", ".employment-type"],
    "posted_date": [".posted", ".date", "time", "span.posted-date"],
    "description": [".description", ".job-desc", "p"],
}


class MustakbilScraper(BaseScraper):
    source_name = "Mustakbil.com"
    base_url = MUSTAKBIL_BASE_URL

    def build_page_url(self, keyword: str, page: int) -> str:
        path = MUSTAKBIL_SEARCH_PATH.format(
            keyword=keyword.replace(" ", "+"), page=page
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
        for sel in MUSTAKBIL_CARD_SELECTORS:
            found = soup.select(sel)
            if found:
                cards = found
                break

        jobs = []
        for card in cards:
            link_el = None
            for sel in MUSTAKBIL_FIELD_SELECTORS["title"]:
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
                "company": self._text_from_candidates(card, MUSTAKBIL_FIELD_SELECTORS["company"]),
                "location": self._text_from_candidates(card, MUSTAKBIL_FIELD_SELECTORS["location"]),
                "salary": self._text_from_candidates(card, MUSTAKBIL_FIELD_SELECTORS["salary"]),
                "job_type": self._text_from_candidates(card, MUSTAKBIL_FIELD_SELECTORS["job_type"]),
                "posted_date": self._text_from_candidates(card, MUSTAKBIL_FIELD_SELECTORS["posted_date"]),
                "description": self._text_from_candidates(card, MUSTAKBIL_FIELD_SELECTORS["description"]),
            })
        return jobs

    def _parse_with_heuristic_fallback(self, soup: BeautifulSoup) -> list[dict]:
        jobs = []
        seen_urls = set()
        job_link_pattern = re.compile(r"/job[s]?[-/]", re.I)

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
