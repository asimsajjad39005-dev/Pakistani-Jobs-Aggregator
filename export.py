"""
Export helpers: dump the current SQLite jobs table to CSV and JSON.
"""

import csv
import json

from config import CSV_PATH, JSON_PATH
from db import fetch_all_jobs
from utils import logger

FIELDNAMES = [
    "id", "source", "title", "company", "location", "salary",
    "job_type", "posted_date", "url", "description", "scraped_at",
]


def export_csv(path: str = CSV_PATH) -> int:
    jobs = fetch_all_jobs()
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        for job in jobs:
            writer.writerow({k: job.get(k, "") for k in FIELDNAMES})
    logger.info("Exported %d jobs to CSV: %s", len(jobs), path)
    return len(jobs)


def export_json(path: str = JSON_PATH) -> int:
    jobs = fetch_all_jobs()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2, ensure_ascii=False)
    logger.info("Exported %d jobs to JSON: %s", len(jobs), path)
    return len(jobs)


def export_all() -> None:
    export_csv()
    export_json()


if __name__ == "__main__":
    export_all()
