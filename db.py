"""
SQLite persistence layer.

- init_db(): creates the jobs table (URL is UNIQUE -> natural dedup key)
- insert_jobs(): bulk-inserts, skipping (and counting) duplicates by URL
- filter_jobs(): simple query helper used by the CLI / other code
"""

import sqlite3
from contextlib import contextmanager

from config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source          TEXT NOT NULL,
    title           TEXT NOT NULL,
    company         TEXT,
    location        TEXT,
    salary          TEXT,
    job_type        TEXT,
    posted_date     TEXT,
    url             TEXT NOT NULL UNIQUE,
    description     TEXT,
    scraped_at      TEXT DEFAULT (datetime('now'))
);
"""

INDEX = "CREATE INDEX IF NOT EXISTS idx_jobs_url ON jobs(url);"


@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(SCHEMA)
        conn.execute(INDEX)


def insert_jobs(jobs: list[dict]) -> tuple[int, int]:
    """
    Insert a list of job dicts. Returns (inserted_count, duplicate_count).
    Dedup is enforced by the UNIQUE constraint on `url`.
    """
    inserted, duplicates = 0, 0
    with get_connection() as conn:
        for job in jobs:
            try:
                conn.execute(
                    """
                    INSERT INTO jobs
                        (source, title, company, location, salary,
                         job_type, posted_date, url, description)
                    VALUES (:source, :title, :company, :location, :salary,
                            :job_type, :posted_date, :url, :description)
                    """,
                    job,
                )
                inserted += 1
            except sqlite3.IntegrityError:
                # url already exists -> duplicate, skip
                duplicates += 1
    return inserted, duplicates


def fetch_all_jobs() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM jobs ORDER BY id DESC").fetchall()
        return [dict(row) for row in rows]


def _extract_min_salary(salary_text: str) -> float:
    """Best-effort numeric extraction from a standardized salary string."""
    import re
    numbers = re.findall(r"[\d,]+", salary_text or "")
    numbers = [n.replace(",", "") for n in numbers if n.replace(",", "").isdigit()]
    return float(numbers[0]) if numbers else 0.0


def filter_jobs(keyword: str = None, location: str = None,
                min_salary: float = None) -> list[dict]:
    """
    Query the jobs table with optional filters:
      - keyword: matched (case-insensitive) against title, company, description
      - location: matched (case-insensitive) against location
      - min_salary: keep only jobs whose lowest advertised salary figure >= this value
                    (jobs with "Not Disclosed"/unparsable salary are excluded when
                     min_salary is set, since they can't be verified)
    """
    query = "SELECT * FROM jobs WHERE 1=1"
    params = []

    if keyword:
        query += " AND (LOWER(title) LIKE ? OR LOWER(company) LIKE ? OR LOWER(description) LIKE ?)"
        like = f"%{keyword.lower()}%"
        params.extend([like, like, like])

    if location:
        query += " AND LOWER(location) LIKE ?"
        params.append(f"%{location.lower()}%")

    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
        results = [dict(row) for row in rows]

    if min_salary is not None:
        results = [r for r in results if _extract_min_salary(r["salary"]) >= min_salary]

    return results


if __name__ == "__main__":
    init_db()
    print(f"Database initialized at {DB_PATH}")
