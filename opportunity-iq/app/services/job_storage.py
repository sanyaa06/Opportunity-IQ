"""Job storage service to manage JobPosting persistence and idempotency."""
import logging
from datetime import datetime
from typing import Optional

from app.db.models import Job, JobStatus
from app.models.job import JobPosting
from app.repositories.job_repository import JobRepository, RepositoryError
from app.services.job_indexer import JobIndexerService

logger = logging.getLogger(__name__)


class JobStorageError(Exception):
    """Exception raised for job storage logic failures."""
    pass


class JobStorageService:
    """
    Service to process and store normalized JobPosting objects.
    Ensures that existing jobs are updated deterministically without overriding
    core state fields.
    """
    def __init__(self, repository: JobRepository, indexer: Optional[JobIndexerService] = None):
        self.repository = repository
        self.indexer = indexer

    def store_job(self, job_posting: JobPosting) -> str:
        """
        Accepts a normalized JobPosting and saves or updates it in the repository.

        Returns
        -------
        str
            "NEW" if the job was inserted.
            "EXISTING" if the job was updated.
        """
        try:
            # Extract fields from nested structures
            provider = job_posting.source_info.platform.value
            provider_job_id = job_posting.source_info.external_job_id or job_posting.job_id
            
            canonical_url = None
            if job_posting.source_info.original_url:
                canonical_url = str(job_posting.source_info.original_url)
            elif job_posting.application_url:
                canonical_url = str(job_posting.application_url)
            else:
                canonical_url = f"urn:uuid:{job_posting.job_id}"

            # Check if job exists by canonical URL
            existing_job = self.repository.find_by_canonical_url(canonical_url)
            
            # Or check by provider and provider_job_id
            if not existing_job and provider_job_id:
                existing_job = self.repository.find_by_provider_id(
                    provider=provider,
                    provider_job_id=provider_job_id,
                )

            now = datetime.utcnow()

            if existing_job:
                # Update metadata but preserve state
                existing_job.normalized_payload = job_posting.model_dump(mode="json")
                existing_job.title = job_posting.title
                existing_job.company = job_posting.company_name
                existing_job.location = job_posting.location
                if job_posting.employment_type:
                    existing_job.employment_type = job_posting.employment_type
                if job_posting.workplace_type:
                    existing_job.workplace_type = job_posting.workplace_type.value
                if job_posting.min_years_experience is not None:
                    existing_job.experience_level = str(job_posting.min_years_experience)
                
                # Update Salary if present in new payload
                if job_posting.salary_range:
                    if job_posting.salary_range.min_salary is not None:
                        existing_job.salary_min = job_posting.salary_range.min_salary
                    if job_posting.salary_range.max_salary is not None:
                        existing_job.salary_max = job_posting.salary_range.max_salary
                    if job_posting.salary_range.currency is not None:
                        existing_job.salary_currency = job_posting.salary_range.currency

                existing_job.last_seen_at = now
                
                # We specifically do NOT overwrite:
                # first_seen_at, status, priority, evaluation_json

                self.repository.update(existing_job)
                if self.indexer is not None:
                    self.indexer.index_job(existing_job.id, job_posting)
                logger.info(f"job updated: {canonical_url}")
                return "EXISTING"

            else:
                posted_dt = None
                if job_posting.posted_date:
                    posted_dt = datetime.combine(job_posting.posted_date, datetime.min.time())

                # Insert new record
                new_job = Job(
                    provider=provider,
                    provider_job_id=provider_job_id,
                    canonical_url=canonical_url,
                    application_url=str(job_posting.application_url) if job_posting.application_url else None,
                    title=job_posting.title,
                    company=job_posting.company_name,
                    location=job_posting.location,
                    employment_type=job_posting.employment_type,
                    workplace_type=job_posting.workplace_type.value if job_posting.workplace_type else None,
                    experience_level=str(job_posting.min_years_experience) if job_posting.min_years_experience is not None else None,
                    salary_min=job_posting.salary_range.min_salary if job_posting.salary_range else None,
                    salary_max=job_posting.salary_range.max_salary if job_posting.salary_range else None,
                    salary_currency=job_posting.salary_range.currency if job_posting.salary_range else None,
                    posted_at=posted_dt,
                    first_seen_at=now,
                    last_seen_at=now,
                    status=JobStatus.NEW,
                    normalized_payload=job_posting.model_dump(mode="json"),
                )
                self.repository.save(new_job)
                if self.indexer is not None:
                    self.indexer.index_job(new_job.id, job_posting)
                logger.info(f"job inserted: {canonical_url}")
                return "NEW"

        except RepositoryError as exc:
            raise JobStorageError(f"Repository operation failed during storage: {exc}") from exc
        except Exception as exc:
            raise JobStorageError(f"Unexpected error during job storage: {exc}") from exc
