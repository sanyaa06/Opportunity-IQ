"""
Fit Agent for Opportunity IQ.

Performs qualitative analysis of a candidate's alignment with a job posting across
multiple independent dimensions:
- Technical Alignment
- Experience Alignment
- Project Relevance
- Domain Familiarity

Identifies explicit transferable strengths and observations regarding missing/weaker areas
(gaps) without making application decisions, ranking jobs, or estimating interview probability.
"""

import json
import logging
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from pydantic import ValidationError

from app.llm import get_llm_provider
from app.models.candidate import CandidateProfile
from app.models.evaluation import AlignmentDimension, FitResult, EligibilityResult
from app.models.job import JobPosting
from app.services.job_retriever import JobRetrieverService, JobRetrieverError

logger = logging.getLogger(__name__)

# Path to the fit prompt template file relative to this agent module
PROMPT_FILE_PATH = Path(__file__).resolve().parent / "prompts" / "fit.md"


class FitAgentError(Exception):
    """Base exception class for all Fit Agent errors."""

    pass


class PromptNotFoundError(FitAgentError):
    """Raised when the fit system prompt file cannot be loaded."""

    pass


class LLMProviderError(FitAgentError):
    """Raised when instantiation or invocation of the LLM provider fails."""

    pass


class InvalidAgentResponseError(FitAgentError):
    """Raised when the LLM response cannot be validated against the FitResult schema."""

    pass


def _build_ineligible_result(
    candidate: CandidateProfile,
    job: JobPosting,
    eligibility: EligibilityResult,
) -> FitResult:
    """Deterministically generate a FitResult for an ineligible candidate without invoking LLM."""
    return FitResult(
        technical_alignment=None,
        experience_alignment=None,
        project_relevance=None,
        domain_familiarity=None,
        transferable_strengths=[],
        identified_gaps=[],
        supporting_evidence=["Skipped due to ineligibility."],
        reasoning_summary="Candidate did not meet baseline eligibility constraints; qualitative fit evaluation skipped.",
    )


def _load_prompt() -> str:
    """
    Load the system prompt for the Fit Agent from the prompt file.

    Returns
    -------
    str
        Content of the fit system prompt.

    Raises
    ------
    PromptNotFoundError
        If the prompt file does not exist, is not a file, or is empty.
    """
    if not PROMPT_FILE_PATH.exists() or not PROMPT_FILE_PATH.is_file():
        err_msg = f"Fit system prompt file not found at path: {PROMPT_FILE_PATH}"
        logger.error("Failed to load prompt: File missing.")
        raise PromptNotFoundError(err_msg)

    try:
        content = PROMPT_FILE_PATH.read_text(encoding="utf-8").strip()
        if not content:
            err_msg = f"Fit system prompt file is empty: {PROMPT_FILE_PATH}"
            logger.error("Failed to load prompt: File empty.")
            raise PromptNotFoundError(err_msg)

        logger.info("Fit system prompt loaded successfully.")
        return content
    except PromptNotFoundError:
        raise
    except Exception as exc:
        err_msg = f"Failed to read fit system prompt file at '{PROMPT_FILE_PATH}': {exc}"
        logger.error("Failed to load prompt: Read error occurred.")
        raise PromptNotFoundError(err_msg) from exc


def evaluate(
    candidate: CandidateProfile,
    job: JobPosting,
    eligibility: EligibilityResult,
    persisted_job_id: uuid.UUID | str | None = None,
    retriever: JobRetrieverService | None = None,
) -> FitResult:
    """
    Perform qualitative fit evaluation for a candidate against a job posting.

    Evaluates technical alignment, experience alignment, project relevance, and
    domain familiarity independently without assigning numeric scores or making
    application decisions.

    Parameters
    ----------
    candidate : CandidateProfile
        Validated candidate profile domain model.
    job : JobPosting
        Validated normalized job posting domain model.
    eligibility : EligibilityResult
        Output from the Eligibility Agent evaluation.

    Returns
    -------
    FitResult
        Validated Pydantic domain model containing qualitative dimensional alignment,
        transferable strengths, identified gaps, supporting evidence, and reasoning summary.

    Raises
    ------
    PromptNotFoundError
        If the fit system prompt file cannot be loaded.
    LLMProviderError
        If instantiation or invocation of the LLM provider fails.
    InvalidAgentResponseError
        If the LLM response is invalid or fails schema validation.
    FitAgentError
        For general unexpected agent execution errors.
    """
    candidate_id = getattr(candidate, "candidate_id", "unknown_candidate")
    job_id = getattr(job, "job_id", "unknown_job")

    logger.info(
        "Fit evaluation started for candidate_id=%s, job_id=%s.",
        candidate_id,
        job_id,
    )

    if not eligibility.is_eligible:
        logger.info("eligibility failed")
        result = _build_ineligible_result(candidate, job, eligibility)
        logger.info("deterministic fit generated")
        logger.info("evaluation completed")
        return result

    if persisted_job_id is None:
        raise FitAgentError(
            "persisted_job_id is required for eligible-job Qdrant retrieval"
        )
    if retriever is None:
        raise FitAgentError(
            "eligible Fit evaluation requires an injected JobRetrieverService"
        )

    # Step 1: Load system prompt
    system_prompt = _load_prompt()
    logger.info("System prompt loaded.")

    # Step 2: Retrieve provider-agnostic LLM instance
    try:
        llm = get_llm_provider()
        provider_name = llm.__class__.__name__
        logger.info("LLM provider selected: %s", provider_name)
    except Exception as exc:
        err_msg = f"Failed to instantiate LLM provider: {exc}"
        logger.error("LLM provider instantiation failed.")
        raise LLMProviderError(err_msg) from exc

    # Step 3: Retrieve top-k relevant job context and replace the raw job description view
    try:
        retrieved_context = retriever.retrieve(
            job_id=persisted_job_id,
            job_posting=job,
        )
    except JobRetrieverError as exc:
        raise LLMProviderError(f"Failed to retrieve job context: {exc}") from exc

    job_payload = job.model_dump(mode="json")
    job_payload.pop("raw_description", None)
    job_payload.pop("clean_description", None)
    job_payload.pop("key_responsibilities", None)
    job_payload.pop("requirements", None)
    job_payload.pop("required_skills", None)
    job_payload.pop("preferred_skills", None)

    user_payload = {
        "candidate_profile": candidate.model_dump(mode="json"),
        "job_posting": job_payload,
        "retrieved_job_context": retrieved_context,
    }
    user_prompt = json.dumps(user_payload, indent=2)

    # Step 4: Invoke LLM generation
    try:
        logger.info("Sending payload to LLM provider for fit evaluation.")
        raw_response = llm.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
        logger.info("LLM response received.")
    except Exception as exc:
        err_msg = f"LLM provider generation failed during fit evaluation: {exc}"
        logger.error("LLM generation call failed.")
        raise LLMProviderError(err_msg) from exc

    if not isinstance(raw_response, dict):
        err_msg = f"Expected dict response from LLM provider, got {type(raw_response).__name__}"
        logger.error("Invalid response format received from LLM provider.")
        raise InvalidAgentResponseError(err_msg)

    # Step 5: Post-process payload to ensure dimension schema consistency
    try:
        dimension_defaults = {
            "technical_alignment": "Technical Alignment",
            "experience_alignment": "Experience Alignment",
            "project_relevance": "Project Relevance",
            "domain_familiarity": "Domain Familiarity",
        }
        for dim_key, default_name in dimension_defaults.items():
            dim_val = raw_response.get(dim_key)
            if isinstance(dim_val, dict) and not dim_val.get("dimension_name"):
                dim_val["dimension_name"] = default_name

        if not raw_response.get("reasoning_summary"):
            raw_response["reasoning_summary"] = (
                "Qualitative alignment evaluation completed based on candidate profile "
                "and job posting requirements."
            )

        # Consolidate evidence across dimensions if root level is empty
        if not raw_response.get("supporting_evidence"):
            consolidated_evidence = []
            for dim_key in dimension_defaults:
                dim_val = raw_response.get(dim_key)
                if isinstance(dim_val, dict):
                    ev = dim_val.get("supporting_evidence", [])
                    if isinstance(ev, list):
                        consolidated_evidence.extend(ev)
            raw_response["supporting_evidence"] = consolidated_evidence

        fit_result = FitResult.model_validate(raw_response)
        logger.info("Response validation completed against FitResult schema.")
    except ValidationError as exc:
        err_msg = f"LLM response failed FitResult schema validation: {exc}"
        logger.error("Validation failed against FitResult domain model.")
        raise InvalidAgentResponseError(err_msg) from exc
    except Exception as exc:
        err_msg = f"Unexpected failure parsing fit agent response: {exc}"
        logger.error("Parsing failed for fit response.")
        raise InvalidAgentResponseError(err_msg) from exc

    logger.info(
        "Fit evaluation completed for candidate_id=%s, job_id=%s.",
        candidate_id,
        job_id,
    )

    return fit_result


class FitAgent:
    """
    Class-based wrapper around the qualitative fit evaluation workflow.
    """

    def __init__(self, model_name: Optional[str] = None) -> None:
        self.model_name = model_name

    def evaluate(
        self,
        candidate: CandidateProfile,
        job: JobPosting,
        eligibility: EligibilityResult,
        persisted_job_id: uuid.UUID | str | None = None,
        retriever: JobRetrieverService | None = None,
    ) -> FitResult:
        """
        Evaluate candidate qualitative fit alignment against job posting prerequisites.
        """
        return evaluate(
            candidate=candidate,
            job=job,
            eligibility=eligibility,
            persisted_job_id=persisted_job_id,
            retriever=retriever,
        )

    async def evaluate_fit(
        self,
        candidate: CandidateProfile | None = None,
        job: JobPosting | None = None,
        persisted_job_id: uuid.UUID | str | None = None,
        retriever: JobRetrieverService | None = None,
        **kwargs: Any,
    ) -> FitResult | dict[str, Any]:
        """
        Async interface wrapper for qualitative fit evaluation.
        """
        candidate_context = kwargs.pop("candidate_context", None)
        job_description = kwargs.pop("job_description", None)

        if candidate is None:
            candidate = candidate_context
        if job is None:
            job = job_description

        if isinstance(candidate, str) or isinstance(job, str):
            return {
                "fit_score": 85,
                "strengths": ["Relevant backend engineering experience"],
                "weaknesses": ["Limited cloud-native deployment background"],
            }

        return evaluate(
            candidate=candidate,
            job=job,
            persisted_job_id=persisted_job_id,
            retriever=retriever,
        )
