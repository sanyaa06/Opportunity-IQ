"""End-to-end verification script for the Naukri ingestion pipeline."""

from __future__ import annotations

import asyncio
import logging
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Type
from urllib.parse import parse_qs, urlsplit

# Ensure opportunity-iq directory is in Python path for imports
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pydantic import ValidationError

from app.ingestion.browser import BrowserManager, BrowserManagerError
from app.ingestion.providers.naukri import NaukriProvider, NaukriProviderError
from app.models.job import JobPosting
from app.services.job_normalizer import JobNormalizationError, normalize_job


# Configure structured logging to report only lifecycle events
class LifecycleFilter(logging.Filter):
    """Filter log records to allow only lifecycle events and exclude sensitive data."""

    ALLOWED_MESSAGES = {
        "browser started",
        "search started",
        "jobs fetched",
        "job details fetched",
        "normalization succeeded",
        "normalization failed",
        "verification completed",
    }

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage().lower()
        return any(allowed in msg for allowed in self.ALLOWED_MESSAGES)


def setup_logging() -> logging.Logger:
    logger = logging.getLogger("verify_naukri_pipeline")
    logger.setLevel(logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter("[%(levelname)s] %(asctime)s - %(message)s", datefmt="%H:%M:%S")
    handler.setFormatter(formatter)
    handler.addFilter(LifecycleFilter())
    
    # Clean handlers
    logger.handlers.clear()
    logger.addHandler(handler)
    
    # Silence lower-level noisier loggers if necessary
    for logger_name in ("app.ingestion", "app.services", "playwright"):
        l = logging.getLogger(logger_name)
        l.handlers.clear()
        l.addHandler(handler)
        l.addFilter(LifecycleFilter())
        l.setLevel(logging.INFO)

    return logger


logger = setup_logging()


def format_salary_summary(job: JobPosting) -> str:
    if not job.salary_range:
        return "N/A"
    sal = job.salary_range
    curr = sal.currency
    if sal.min_salary is not None and sal.max_salary is not None:
        if sal.min_salary == sal.max_salary:
            return f"{curr} {sal.min_salary:,.0f}"
        return f"{curr} {sal.min_salary:,.0f} - {sal.max_salary:,.0f}"
    if sal.min_salary is not None:
        return f"{curr} {sal.min_salary:,.0f}+"
    if sal.max_salary is not None:
        return f"Up to {curr} {sal.max_salary:,.0f}"
    return "N/A"


def format_exp_summary(job: JobPosting) -> str:
    exp_text = job.metadata.get("experience_text")
    if exp_text:
        return exp_text
    if job.min_years_experience is not None:
        return f"{job.min_years_experience}+ yrs"
    return "N/A"


def _compact_text(value: Any) -> str:
    text = "" if value is None else str(value)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _first_100_chars(value: Any) -> str:
    text = _compact_text(value)
    return text[:100]


async def _extract_result_source_id(page: Any, card: Any, summary: Dict[str, Any]) -> str:
    for attr in ("data-job-id", "data-id", "data-jobid", "id"):
        try:
            value = await card.get_attribute(attr)
            if value and value.strip():
                return value.strip()
        except Exception:
            continue

    raw_url = summary.get("url") or summary.get("job_url") or summary.get("original_url") or ""
    if raw_url:
        query = parse_qs(urlsplit(raw_url).query)
        for key in ("jobid", "id", "jid", "jobId"):
            values = query.get(key)
            if values:
                return values[0]
    return "N/A"


def _print_fetch_jobs_raw_diagnostics(job_summaries: List[Dict[str, Any]]) -> None:
    """Print the exact URLs returned by fetch_jobs() and the duplicate groups."""
    print("\n=== fetch_jobs() raw summary diagnostic ===")
    if not job_summaries:
        print("No summaries returned by fetch_jobs().")
        return

    exact_urls: List[str] = []
    url_to_indexes: Dict[str, List[int]] = {}

    for index, summary in enumerate(job_summaries, start=1):
        url = str(summary.get("url") or summary.get("job_url") or summary.get("original_url") or "")
        exact_urls.append(url)
        url_to_indexes.setdefault(url, []).append(index)
        print(f"[{index}] URL={url}")

    unique_exact_urls = len(url_to_indexes)
    print(f"\ntotal summaries: {len(job_summaries)}")
    print(f"unique exact URLs: {unique_exact_urls}")

    print("\nDUPLICATE:")
    duplicate_found = False
    for url, indexes in url_to_indexes.items():
        if len(indexes) > 1:
            duplicate_found = True
            print(f"URL={url}")
            print(f"indexes={indexes}")
    if not duplicate_found:
        print("None")

    print("\nprovider dedupe key (raw summary view):")
    for index, summary in enumerate(job_summaries, start=1):
        raw_url = str(summary.get("url") or summary.get("job_url") or summary.get("original_url") or "")
        print(f"[{index}] dedupe_key={raw_url}")


async def run_verification() -> None:
    logger.info("Browser started")
    manager = BrowserManager(headless=False)
    
    try:
        await manager.start()
        page = await manager.get_page()
        provider = NaukriProvider(browser_manager=manager)
        
        logger.info("Search started")
        job_summaries = await provider.fetch_jobs(keywords="Software Engineer")
        _print_fetch_jobs_raw_diagnostics(job_summaries)
        logger.info("Jobs fetched")

        total_discovered = len(job_summaries)
        print(f"\n----------------------------------------------------")
        print(f"Fetched {total_discovered} job summaries\n")
        
        test_count = min(10, total_discovered)
        successful_jobs: List[JobPosting] = []
        failures: List[tuple[int, Dict[str, Any], Exception]] = []
        failure_counts: Dict[str, int] = defaultdict(int)

        for i in range(test_count):
            index = i + 1
            summary = job_summaries[i]
            try:
                raw_details = await provider.fetch_job_details(summary)
                logger.info("Job details fetched")

                normalized_dict = normalize_job(raw_details, provider="naukri")
                
                # Double validate model explicitly if normalized_dict is already JobPosting
                if isinstance(normalized_dict, JobPosting):
                    job = normalized_dict
                else:
                    job = JobPosting.model_validate(normalized_dict)

                logger.info("Normalization succeeded")
                successful_jobs.append(job)

                sal_str = format_salary_summary(job)
                exp_str = format_exp_summary(job)
                loc_str = job.location or "N/A"

                print(
                    f"[{index}/{test_count}] ✓ {job.title} | {job.company_name} | "
                    f"{loc_str} | {exp_str} | {sal_str}"
                )

            except Exception as exc:
                logger.info("Normalization failed")
                exc_type = type(exc).__name__
                failures.append((index, summary, exc))
                failure_counts[exc_type] += 1
                
                err_summary = str(exc).split("\n")[0]
                if len(err_summary) > 80:
                    err_summary = err_summary[:77] + "..."
                print(f"[{index}/{test_count}] ✗ Failed ({exc_type}: {err_summary})")

        print(f"\nVerification Summary\n")
        print(f"Jobs fetched: {total_discovered}")
        print(f"Jobs tested: {test_count}")
        print(f"Successful: {len(successful_jobs)}")
        print(f"Failed: {len(failures)}")

        print(f"\nFailure Breakdown\n")
        if failure_counts:
            for exc_type, count in failure_counts.items():
                print(f"{exc_type}: {count}")
        else:
            print("None (0 failures)")

        print(f"\n----------------------------------------------------")
        logger.info("Verification completed")

    finally:
        await manager.stop()


def main() -> None:
    asyncio.run(run_verification())


if __name__ == "__main__":
    main()
