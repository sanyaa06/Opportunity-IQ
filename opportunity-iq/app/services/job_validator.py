"""
Job Validator Service for Opportunity IQ.

Provides a deterministic validation boundary that converts normalized job dictionaries
into strongly typed JobPosting Pydantic domain models.
"""

import logging
from typing import Any, Dict

from pydantic import ValidationError

from app.models.job import JobPosting

logger = logging.getLogger(__name__)


class JobValidationError(Exception):
    """Base exception class for job posting validation errors."""

    pass


class InvalidJobPostingError(JobValidationError):
    """Raised when job posting data fails Pydantic schema validation."""

    pass


class EmptyJobPostingError(JobValidationError):
    """Raised when the input job posting dictionary is empty or None."""

    pass


def validate_job(data: dict) -> JobPosting:
    """
    Validate a normalized job posting dictionary and return
    a strongly typed JobPosting model instance.

    Parameters
    ----------
    data : dict
        Normalized dictionary containing job posting fields.

    Returns
    -------
    JobPosting
        Validated Pydantic JobPosting domain model instance.

    Raises
    ------
    EmptyJobPostingError
        If the provided dictionary is None, empty, or not a dictionary.
    InvalidJobPostingError
        If validation against the JobPosting model fails.
    JobValidationError
        For unexpected validation errors.
    """
    if not isinstance(data, dict) or not data:
        err_msg = "Cannot validate job posting: Provided data dictionary is empty or invalid."
        logger.error("Job validation failed: %s", err_msg)
        raise EmptyJobPostingError(err_msg)

    logger.info(
        "Starting job posting schema validation (job_id: %s).", data.get("job_id")
    )

    try:
        job = JobPosting.model_validate(data)
    except ValidationError as exc:
        err_msg = (
            f"Job posting schema validation failed with {exc.error_count()} error(s)."
        )
        logger.error("Job validation failed: %s", err_msg)
        raise InvalidJobPostingError(
            f"Job posting schema validation failed: {exc}"
        ) from exc
    except Exception as exc:
        err_msg = f"Unexpected error during job posting validation: {exc}"
        logger.error("Job validation failed: %s", err_msg)
        raise JobValidationError(err_msg) from exc

    logger.info(
        "Job posting validation completed successfully (job_id: %s).", job.job_id
    )
    return job
