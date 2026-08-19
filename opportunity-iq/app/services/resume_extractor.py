"""
Resume Extractor Service for Opportunity IQ.

Transforms raw resume text into a structured Python dictionary using the provider-agnostic
LLM abstraction layer and system prompt definition.
"""

import logging
from pathlib import Path
from typing import Any, Dict

from app.llm import get_llm_provider

logger = logging.getLogger(__name__)

# Path to the resume extraction prompt template relative to this service file
PROMPT_FILE_PATH = (
    Path(__file__).resolve().parent.parent
    / "agents"
    / "prompts"
    / "resume_extraction.md"
)


class ResumeExtractionError(Exception):
    """Base exception class for resume extraction service errors."""

    pass


class EmptyResumeTextError(ResumeExtractionError):
    """Raised when the provided resume text is empty or whitespace-only."""

    pass


class PromptNotFoundError(ResumeExtractionError):
    """Raised when the resume extraction system prompt file cannot be found."""

    pass


class LLMProviderError(ResumeExtractionError):
    """Raised when the underlying LLM provider fails during generation."""

    pass


class InvalidResponseFormatError(ResumeExtractionError):
    """Raised when the LLM response is not a valid Python dictionary."""

    pass


def _load_prompt() -> str:
    """
    Load the system prompt template from the Markdown file.

    Returns:
        str: Content of the resume extraction system prompt.

    Raises:
        PromptNotFoundError: If the prompt Markdown file does not exist.
        ResumeExtractionError: If reading the prompt file fails.
    """
    if not PROMPT_FILE_PATH.exists() or not PROMPT_FILE_PATH.is_file():
        err_msg = (
            f"Resume extraction prompt file not found at path: {PROMPT_FILE_PATH}"
        )
        logger.error(err_msg)
        raise PromptNotFoundError(err_msg)

    try:
        prompt_content = PROMPT_FILE_PATH.read_text(encoding="utf-8").strip()
        if not prompt_content:
            err_msg = f"Resume extraction prompt file is empty: {PROMPT_FILE_PATH}"
            logger.error(err_msg)
            raise ResumeExtractionError(err_msg)

        logger.debug(
            "Successfully loaded resume extraction system prompt (%d chars)",
            len(prompt_content),
        )
        return prompt_content
    except Exception as exc:
        if isinstance(exc, ResumeExtractionError):
            raise
        err_msg = f"Failed to read prompt file at '{PROMPT_FILE_PATH}': {exc}"
        logger.error(err_msg)
        raise ResumeExtractionError(err_msg) from exc


def extract_candidate_profile(resume_text: str) -> Dict[str, Any]:
    """
    Extract structured candidate information from raw resume text using the LLM.

    Parameters
    ----------
    resume_text : str
        The raw text extracted from a candidate's resume PDF or document.

    Returns
    -------
    dict
        Structured candidate profile dictionary extracted by the LLM.

    Raises
    ------
    EmptyResumeTextError
        If resume_text is empty or contains only whitespace.
    PromptNotFoundError
        If the required prompt Markdown file is missing.
    LLMProviderError
        If invocation of the LLM provider fails.
    InvalidResponseFormatError
        If the provider response is not a dictionary.
    ResumeExtractionError
        For unexpected service-level failures.
    """
    if not resume_text or not resume_text.strip():
        err_msg = "Cannot extract candidate profile: Provided resume_text is empty."
        logger.error(err_msg)
        raise EmptyResumeTextError(err_msg)

    logger.info("Starting candidate profile extraction process.")

    # Step 1: Load system prompt
    system_prompt = _load_prompt()

    # Step 2: Retrieve provider instance
    try:
        llm = get_llm_provider()
    except Exception as exc:
        err_msg = f"Failed to instantiate LLM provider: {exc}"
        logger.error(err_msg)
        raise LLMProviderError(err_msg) from exc

    # Step 3: Invoke LLM generation
    try:
        logger.info("Sending resume text payload to LLM provider for extraction.")
        result = llm.generate(
            system_prompt=system_prompt,
            user_prompt=resume_text,
        )
    except Exception as exc:
        err_msg = f"LLM provider generation failed during resume extraction: {exc}"
        logger.error(err_msg)
        raise LLMProviderError(err_msg) from exc

    # Step 4: Validate output dictionary
    if not isinstance(result, dict):
        err_msg = (
            f"Expected dict response from LLM provider, got {type(result).__name__}"
        )
        logger.error(err_msg)
        raise InvalidResponseFormatError(err_msg)

    logger.info(
        "Candidate profile extraction completed successfully with %d top-level keys.",
        len(result),
    )

    return result
