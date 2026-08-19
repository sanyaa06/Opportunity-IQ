"""
Resume Pipeline Orchestration Service for Opportunity IQ.

Orchestrates the resume ingestion workflow from PDF reading, LLM profile extraction,
to Pydantic model validation.
"""

import logging
from pathlib import Path

from app.models.candidate import CandidateProfile
from app.services.profile_validator import validate_candidate_profile
from app.services.resume_extractor import extract_candidate_profile
from app.services.resume_reader import read_resume

logger = logging.getLogger(__name__)


def process_resume(file_path: str | Path) -> CandidateProfile:
    """
    Execute the complete resume ingestion pipeline.

    Parameters
    ----------
    file_path : str | Path
        Path to the candidate resume PDF.

    Returns
    -------
    CandidateProfile
        Fully validated candidate profile.

    Raises
    ------
    Exception
        Re-raises any downstream service exceptions encountered during
        file reading, profile extraction, or schema validation.
    """
    path = Path(file_path)
    file_name = path.name

    logger.info("Resume pipeline started for file: %s", file_name)

    try:
        # Step 1: Read and extract raw text from resume PDF
        resume_text = read_resume(file_path)
        logger.info("Resume successfully read for file: %s", file_name)

        # Step 2: Extract structured candidate profile dictionary via LLM
        candidate_dict = extract_candidate_profile(resume_text)
        logger.info("Candidate extraction completed for file: %s", file_name)

        # Step 3: Validate candidate profile dictionary into domain model
        candidate = validate_candidate_profile(candidate_dict)
        logger.info("Candidate validation completed for file: %s", file_name)

        logger.info(
            "Resume pipeline completed successfully for file: %s", file_name
        )
        return candidate

    except Exception as exc:
        logger.error(
            "Resume pipeline failure for file '%s': %s", file_name, exc
        )
        raise
