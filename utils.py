"""
Shared helpers: HTTP session with retries + UA rotation, text cleaning,
salary standardization, and relative-date -> real-date conversion.
"""

import logging
import random
import re
import time
from datetime import datetime, timedelta

import requests

from config import (
    USER_AGENTS,
    MIN_SLEEP,
    MAX_SLEEP,
    MAX_RETRIES,
    REQUEST_TIMEOUT,
    BACKOFF_BASE,
    LOG_PATH,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler(LOG_PATH), logging.StreamHandler()],
)
logger = logging.getLogger("pk_jobs_scraper")


def random_headers() -> dict:
    """Build a header set with a randomly-picked, realistic browser UA."""
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
                  "image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    }


def polite_sleep(min_s: float = MIN_SLEEP, max_s: float = MAX_SLEEP) -> None:
    """Sleep a random amount to avoid hammering the target server."""
    delay = random.uniform(min_s, max_s)
    time.sleep(delay)


def fetch_url(url: str, session: requests.Session = None) -> requests.Response | None:
    """
    GET a URL with UA rotation, timeout, and retry-with-backoff logic.
    Returns the Response on success, or None if all retries fail.
    """
    sess = session or requests
    last_error = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = sess.get(
                url, headers=random_headers(), timeout=REQUEST_TIMEOUT
            )
            if response.status_code == 200:
                return response
            if response.status_code in (403, 429):
                logger.warning(
                    "Got status %s for %s (attempt %d/%d) - backing off",
                    response.status_code, url, attempt, MAX_RETRIES,
                )
            else:
                logger.warning(
                    "Unexpected status %s for %s (attempt %d/%d)",
                    response.status_code, url, attempt, MAX_RETRIES,
                )
            last_error = f"HTTP {response.status_code}"
        except requests.RequestException as exc:
            last_error = str(exc)
            logger.warning(
                "Request error on %s (attempt %d/%d): %s",
                url, attempt, MAX_RETRIES, exc,
            )

        if attempt < MAX_RETRIES:
            backoff = BACKOFF_BASE ** attempt + random.uniform(0, 1)
            time.sleep(backoff)

    logger.error("Failed to fetch %s after %d attempts: %s", url, MAX_RETRIES, last_error)
    return None


# ---------------------------------------------------------------------------
# Cleaning helpers
# ---------------------------------------------------------------------------

def clean_text(value: str | None) -> str:
    """Collapse whitespace/newlines and strip. Returns '' for None."""
    if not value:
        return ""
    return re.sub(r"\s+", " ", value).strip()


def standardize_salary(raw: str | None) -> str:
    """
    Normalize salary strings into a consistent 'PKR X - Y / period' format
    (or 'Not Disclosed' when absent/unclear).

    Examples handled:
        "PKR 50,000 - 70,000"       -> "PKR 50,000 - 70,000 / month"
        "Rs. 40000 to 60000"        -> "PKR 40,000 - 60,000 / month"
        "100,000/month"             -> "PKR 100,000 / month"
        "Salary Not Disclosed"      -> "Not Disclosed"
        None / ""                   -> "Not Disclosed"
    """
    if not raw:
        return "Not Disclosed"

    text = clean_text(raw)
    if not text or "not disclosed" in text.lower() or "negotiable" in text.lower():
        return "Not Disclosed" if "negotiable" not in text.lower() else "Negotiable"

    # Normalize currency wording
    text = re.sub(r"(?i)\bRs\.?\b", "PKR", text)
    text = re.sub(r"(?i)\bPKR\b", "PKR", text)
    if "PKR" not in text.upper():
        text = f"PKR {text}"

    # Extract numeric figures
    numbers = re.findall(r"[\d,]+(?:\.\d+)?", text)
    numbers = [n for n in numbers if n.replace(",", "").strip() != ""]

    period = "month"
    if re.search(r"(?i)hour", text):
        period = "hour"
    elif re.search(r"(?i)year|annum|annual", text):
        period = "year"
    elif re.search(r"(?i)day", text):
        period = "day"

    if len(numbers) >= 2:
        low, high = numbers[0], numbers[1]
        return f"PKR {low} - {high} / {period}"
    if len(numbers) == 1:
        return f"PKR {numbers[0]} / {period}"

    return "Not Disclosed"


def normalize_job_type(raw: str | None) -> str:
    """Map free-text job type into one of a small set of standard labels."""
    if not raw:
        return "Not Specified"
    text = raw.lower()
    if "remote" in text or "work from home" in text or "wfh" in text:
        return "Remote"
    if "part" in text:
        return "Part-time"
    if "intern" in text:
        return "Internship"
    if "contract" in text or "freelance" in text:
        return "Contract"
    if "full" in text:
        return "Full-time"
    return clean_text(raw).title() or "Not Specified"


def relative_to_date(raw: str | None, reference: datetime = None) -> str:
    """
    Convert a relative date string ("2 days ago", "Today", "Yesterday",
    "3 weeks ago", "1 month ago") into an ISO date (YYYY-MM-DD).
    Falls back to returning the cleaned original string if it cannot
    be parsed, and to today's date if the input is empty.
    """
    reference = reference or datetime.now()
    if not raw:
        return reference.date().isoformat()

    text = clean_text(raw).lower()

    if "today" in text or "just now" in text or "few hours" in text:
        return reference.date().isoformat()
    if "yesterday" in text:
        return (reference - timedelta(days=1)).date().isoformat()

    match = re.search(r"(\d+)\s*\+?\s*(hour|day|week|month|year)s?\s*ago", text)
    if match:
        amount, unit = int(match.group(1)), match.group(2)
        if unit == "hour":
            delta = timedelta(hours=amount)
        elif unit == "day":
            delta = timedelta(days=amount)
        elif unit == "week":
            delta = timedelta(weeks=amount)
        elif unit == "month":
            delta = timedelta(days=amount * 30)
        else:  # year
            delta = timedelta(days=amount * 365)
        return (reference - delta).date().isoformat()

    # Try to parse an already-absolute date (e.g. "Jul 03, 2026")
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(clean_text(raw), fmt).date().isoformat()
        except ValueError:
            continue

    # Unparseable - keep the cleaned original rather than silently guessing
    return clean_text(raw) or reference.date().isoformat()
