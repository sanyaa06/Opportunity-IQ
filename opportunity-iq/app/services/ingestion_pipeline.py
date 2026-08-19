"""
Ingestion Pipeline orchestrator for OpportunityIQ.
"""
import logging
import time
from typing import Any, Dict, List, Optional

from app.ingestion.base import JobProvider, JobProviderError
from app.models.job import JobPosting, IngestionResult
from app.services.job_normalizer import normalize_job, JobNormalizationError
from app.services.job_deduplicator import deduplicate_jobs
from app.services.job_storage import JobStorageService, JobStorageError

logger = logging.getLogger(__name__)


class IngestionPipelineError(Exception):
    """Base exception for ingestion pipeline errors."""
    pass


class IngestionPipeline:
    """
    Orchestrates the deterministic ingestion of jobs from a provider into persistent storage.
    """

    def __init__(self, provider: JobProvider, storage_service: JobStorageService):
        self.provider = provider
        self.storage_service = storage_service

    async def run(
        self,
        keywords: Optional[str] = None,
        location: Optional[str] = None,
        experience: Optional[str] = None,
        work_mode: Optional[str] = None,
        provider_name: str = "generic",
    ) -> IngestionResult:
        """
        Execute the end-to-end ingestion pipeline.
        """
        logger.info("ingestion started")
        start_time = time.monotonic()
        
        result = IngestionResult()

        try:
            # 1. Fetch Job Summaries
            summaries = await self.provider.fetch_jobs(
                keywords=keywords,
                location=location,
                experience=experience,
                work_mode=work_mode,
            )
            result.jobs_fetched = len(summaries)
            
            # Fetch full details for each summary
            raw_jobs: List[Dict[str, Any]] = []
            for summary in summaries:
                try:
                    detail = await self.provider.fetch_job_details(summary)
                    raw_jobs.append(detail)
                except JobProviderError as exc:
                    logger.warning(f"Failed to fetch details for a job summary: {exc}")
                    result.jobs_failed += 1
                except Exception as exc:
                    logger.error(f"Unexpected error fetching job details: {exc}")
                    result.jobs_failed += 1

            logger.info("provider completed")

            # 2. Normalize Jobs
            normalized_jobs: List[JobPosting] = []
            for raw_job in raw_jobs:
                try:
                    job = normalize_job(raw_job, provider=provider_name)
                    normalized_jobs.append(job)
                except JobNormalizationError as exc:
                    logger.warning(f"Failed to normalize job: {exc}")
                    result.jobs_failed += 1
                except Exception as exc:
                    logger.error(f"Unexpected error during normalization: {exc}")
                    result.jobs_failed += 1
            
            result.jobs_normalized = len(normalized_jobs)
            logger.info("normalization completed")

            # 3. Deduplicate Jobs
            deduplicated_jobs = deduplicate_jobs(normalized_jobs)
            result.jobs_deduplicated = len(deduplicated_jobs)
            logger.info("deduplication completed")

            # 4. Persist Jobs
            persisted_urls: List[str] = []
            for job in deduplicated_jobs:
                try:
                    status = self.storage_service.store_job(job)
                    if status == "NEW":
                        result.jobs_inserted += 1
                        logger.info("job inserted")
                    elif status == "EXISTING":
                        result.jobs_updated += 1
                        logger.info("job updated")
                    # compute canonical url same way storage does so caller can later load persisted records
                    canonical_url = None
                    if job.source_info and job.source_info.original_url:
                        canonical_url = str(job.source_info.original_url)
                    elif job.application_url:
                        canonical_url = str(job.application_url)
                    else:
                        canonical_url = f"urn:uuid:{job.job_id}"
                    persisted_urls.append(canonical_url)
                except JobStorageError as exc:
                    logger.warning(f"Failed to store job: {exc}")
                    result.jobs_failed += 1
                except Exception as exc:
                    logger.error(f"Unexpected error during job storage: {exc}")
                    result.jobs_failed += 1

            # attach list of persisted job canonical urls to the result for downstream consumers
            result.persisted_jobs = persisted_urls
            logger.info("ingestion completed")
            
        except Exception as exc:
            # If a critical failure occurs outside individual job processing loops
            err_msg = f"Ingestion pipeline failed fatally: {exc}"
            logger.error(err_msg)
            raise IngestionPipelineError(err_msg) from exc
        finally:
            end_time = time.monotonic()
            result.processing_time_ms = int((end_time - start_time) * 1000)

        return result
