"""
Job Pipeline Orchestration Service for Opportunity IQ.

Coordinates the complete job ingestion workflow:
1. Fetch raw job postings from a JobProvider instance.
2. Normalize provider-specific raw payloads into standardized job dictionaries.
3. Validate normalized job dictionaries into JobPosting domain models.
"""

import logging
from typing import List, Optional

from app.ingestion.base import JobProvider
from app.models.job import JobPosting
from app.services.job_normalizer import normalize_job

logger = logging.getLogger(__name__)


def _resolve_provider_name(
    provider: JobProvider,
    provider_name: Optional[str] = None,
    raw_job: Optional[dict] = None,
) -> str:
    """
    Resolve the string provider key for job normalization.

    Parameters
    ----------
    provider : JobProvider
        JobProvider instance executing the fetch.
    provider_name : Optional[str]
        Explicit provider name parameter if supplied.
    raw_job : Optional[dict]
        Raw job dictionary payload which may contain a 'source' key.

    Returns
    -------
    str
        Normalized provider name key (e.g. 'naukri', 'linkedin').
    """
    if provider_name and provider_name.strip():
        return provider_name.strip().lower()

    if hasattr(provider, "name") and getattr(provider, "name"):
        return str(getattr(provider, "name")).strip().lower()

    if raw_job and isinstance(raw_job, dict) and raw_job.get("source"):
        return str(raw_job["source"]).strip().lower()

    class_name = provider.__class__.__name__.lower()
    if class_name.endswith("provider"):
        class_name = class_name[:-8]

    return class_name or "generic"


async def process_jobs(
    provider: JobProvider,
    provider_name: Optional[str] = None,
) -> List[JobPosting]:
    """
    Execute the complete job ingestion, normalization, and validation pipeline.

    Parameters
    ----------
    provider : JobProvider
        An instance of a JobProvider (e.g., NaukriProvider).
    provider_name : Optional[str]
        Optional explicit provider identifier (e.g., 'naukri').

    Returns
    -------
    List[JobPosting]
        A list of fully validated JobPosting domain models.

    Raises
    ------
    Exception
        Re-raises any downstream exception encountered during job fetching,
        normalization, or validation without suppression.
    """
    provider_class = provider.__class__.__name__
    logger.info("Job pipeline started for provider: %s", provider_class)

    try:
        # Step 1: Fetch raw job postings from the provider
        logger.info("Fetching raw job postings from provider...")
        raw_jobs = await provider.fetch_jobs()
        logger.info(
            "Jobs fetched successfully. Received %d raw job payload(s).",
            len(raw_jobs),
        )

        processed_jobs: List[JobPosting] = []

        # Step 2 & 3: Normalize and validate each job posting
        for idx, raw_job in enumerate(raw_jobs, start=1):
            resolved_name = _resolve_provider_name(
                provider, provider_name=provider_name, raw_job=raw_job
            )

            # Normalize raw job dictionary
            validated_job = normalize_job(raw_job, provider=resolved_name)
            logger.info(
                "Normalization completed for job #%d (%s).",
                idx,
                validated_job.job_id,
            )

            processed_jobs.append(validated_job)

        logger.info(
            "Job pipeline completed successfully for provider %s. Processed %d job(s).",
            provider_class,
            len(processed_jobs),
        )
        return processed_jobs

    except Exception as exc:
        logger.error(
            "Job pipeline failure for provider %s: %s", provider_class, exc
        )
        raise
