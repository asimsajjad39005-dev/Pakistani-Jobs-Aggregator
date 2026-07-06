"""
Lightweight test suite (no live network calls) covering:
  - text/salary/date cleaning utilities
  - SQLite insert + URL-based dedup
  - filter_jobs()
  - scraper parsing (primary-selector path and heuristic fallback path)

Run with:  python -m pytest tests/ -v
or simply: python tests/test_project.py
"""

import os
import sys
import tempfile
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
# Point the DB at a temp file so tests never touch real data.
config.DB_PATH = tempfile.mktemp(suffix=".db")

from bs4 import BeautifulSoup  # noqa: E402
import utils  # noqa: E402
import db  # noqa: E402
from scrapers.rozee_scraper import RozeeScraper  # noqa: E402


def test_clean_text():
    assert utils.clean_text("  hello   world  \n") == "hello world"
    assert utils.clean_text(None) == ""


def test_standardize_salary():
    assert utils.standardize_salary("PKR 50,000 - 70,000") == "PKR 50,000 - 70,000 / month"
    assert utils.standardize_salary("Rs. 40000 to 60000") == "PKR 40000 - 60000 / month"
    assert utils.standardize_salary(None) == "Not Disclosed"
    assert utils.standardize_salary("Negotiable") == "Negotiable"


def test_normalize_job_type():
    assert utils.normalize_job_type("Remote / WFH") == "Remote"
    assert utils.normalize_job_type("Part Time") == "Part-time"
    assert utils.normalize_job_type(None) == "Not Specified"


def test_relative_to_date():
    ref = datetime(2026, 7, 6)
    assert utils.relative_to_date("2 days ago", ref) == "2026-07-04"
    assert utils.relative_to_date("Today", ref) == "2026-07-06"
    assert utils.relative_to_date("Yesterday", ref) == "2026-07-05"


def test_db_insert_and_dedup():
    db.init_db()
    jobs = [
        {"source": "Test", "title": "Job A", "company": "X", "location": "Lahore",
         "salary": "PKR 50,000 / month", "job_type": "Full-time",
         "posted_date": "2026-07-01", "url": "https://example.com/1", "description": "d"},
        {"source": "Test", "title": "Job A dup", "company": "X", "location": "Lahore",
         "salary": "PKR 50,000 / month", "job_type": "Full-time",
         "posted_date": "2026-07-01", "url": "https://example.com/1", "description": "d"},
    ]
    inserted, dupes = db.insert_jobs(jobs)
    assert inserted == 1
    assert dupes == 1


def test_filter_jobs():
    db.init_db()
    db.insert_jobs([
        {"source": "Test", "title": "Remote Data Analyst", "company": "DataCorp",
         "location": "Remote", "salary": "PKR 90,000 / month", "job_type": "Remote",
         "posted_date": "2026-07-01", "url": "https://example.com/2", "description": "d"},
    ])
    results = db.filter_jobs(keyword="data")
    assert any(j["title"] == "Remote Data Analyst" for j in results)
    results2 = db.filter_jobs(min_salary=100000)
    assert all(j["title"] != "Remote Data Analyst" for j in results2)


def test_rozee_primary_selector_parsing():
    html = """
    <div class="job">
      <h3 class="s-18"><a href="/job/1">Backend Engineer</a></h3>
      <div class="cname"><a>Acme</a></div>
      <div class="jloc">Karachi</div>
    </div>
    """
    soup = BeautifulSoup(html, "lxml")
    jobs = RozeeScraper().parse_listing_page(soup)
    assert len(jobs) == 1
    assert jobs[0]["title"] == "Backend Engineer"


def test_rozee_fallback_parsing():
    html = """
    <div class="unknown-new-layout">
      <a href="/job/2-marketing-lead">Marketing Lead</a>
      <span>BrandCo | Lahore, Pakistan | 5 days ago | Lead campaigns</span>
    </div>
    """
    soup = BeautifulSoup(html, "lxml")
    jobs = RozeeScraper().parse_listing_page(soup)
    assert len(jobs) == 1
    assert jobs[0]["title"] == "Marketing Lead"


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    passed = 0
    for t in tests:
        t()
        passed += 1
        print(f"PASSED: {t.__name__}")
    print(f"\n{passed}/{len(tests)} tests passed")
