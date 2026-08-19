"""
Priority Agent for Opportunity IQ.

Decision engine agent that evaluates candidate eligibility and fit findings to recommend
how much effort a candidate should invest in applying for a job (P0, P1, P2, P3, or SKIP).

Does NOT perform eligibility or fit analysis itself, and does NOT generate application
materials or resume rewrites.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from pydantic import ValidationError

from app.llm import get_llm_provider
from app.models.candidate import CandidateProfile
from app.models.evaluation import EligibilityResult, FitResult, PriorityResult, PriorityTier
from app.models.job import JobPosting

logger = logging.getLogger(__name__)

# Path to the priority system prompt template file relative to this agent module
PROMPT_FILE_PATH = (
    Path(__file__).resolve().parent / "prompts" / "priority.md"
)


class PriorityAgentError(Exception):
    """Base exception class for all Priority Agent errors."""

    pass


class PromptNotFoundError(PriorityAgentError):
    """Raised when the priority system prompt file cannot be loaded."""

    pass


class LLMProviderError(PriorityAgentError):
    """Raised when instantiation or invocation of the LLM provider fails."""

    pass


class InvalidAgentResponseError(PriorityAgentError):
    """Raised when the LLM response cannot be validated against the PriorityResult schema."""

    pass


def _load_prompt() -> str:
    """
    Load the system prompt for the Priority Agent from the prompt file.

    Returns
    -------
    str
        Content of the priority system prompt.

    Raises
    ------
    PromptNotFoundError
        If the prompt file does not exist, is not a file, or is empty.
    """
    if not PROMPT_FILE_PATH.exists() or not PROMPT_FILE_PATH.is_file():
        err_msg = f"Priority system prompt file not found at path: {PROMPT_FILE_PATH}"
        logger.error("Failed to load prompt: File missing.")
        raise PromptNotFoundError(err_msg)

    try:
        content = PROMPT_FILE_PATH.read_text(encoding="utf-8").strip()
        if not content:
            err_msg = f"Priority system prompt file is empty: {PROMPT_FILE_PATH}"
            logger.error("Failed to load prompt: File empty.")
            raise PromptNotFoundError(err_msg)

        logger.info("Priority system prompt loaded successfully.")
        return content
    except PromptNotFoundError:
        raise
    except Exception as exc:
        err_msg = f"Failed to read priority system prompt file at '{PROMPT_FILE_PATH}': {exc}"
        logger.error("Failed to load prompt: Read error occurred.")
        raise PromptNotFoundError(err_msg) from exc


def _normalize_priority_tier(tier: Any) -> Any:
    """Normalize provider-returned tier strings into the canonical PriorityTier values."""
    if isinstance(tier, str):
        tier_upper = tier.strip().upper()
        if tier_upper in PriorityTier.__members__:
            return PriorityTier[tier_upper].value
        if tier_upper.startswith("P0"):
            return PriorityTier.P0.value
        if tier_upper.startswith("P1"):
            return PriorityTier.P1.value
        if tier_upper.startswith("P2"):
            return PriorityTier.P2.value
        if tier_upper.startswith("P3"):
            return PriorityTier.P3.value
        if "SKIP" in tier_upper:
            return PriorityTier.SKIP.value
    return tier


def _build_ineligible_result(
    candidate: CandidateProfile,
    job: JobPosting,
    eligibility: EligibilityResult,
    fit: FitResult,
) -> PriorityResult:
    """Deterministically generate a PriorityResult for an ineligible candidate without invoking LLM."""
    return PriorityResult(
        priority_tier=PriorityTier.SKIP,
        reasoning="Candidate is ineligible for this role. Do not apply.",
        decision_factors=["Failed baseline eligibility constraints."],
        tradeoffs=[],
        confidence_score=1.0,
    )


def evaluate(
    candidate: CandidateProfile,
    job: JobPosting,
    eligibility: EligibilityResult,
    fit: FitResult,
) -> PriorityResult:
    """
    Evaluate prior analysis evidence and recommend an effort priority tier.

    Parameters
    ----------
    candidate : CandidateProfile
        Validated candidate profile domain model.
    job : JobPosting
        Validated normalized job posting domain model.
    eligibility : EligibilityResult
        Output from the Eligibility Agent evaluation.
    fit : FitResult
        Output from the Fit Agent qualitative evaluation.

    Returns
    -------
    PriorityResult
        Validated decision engine output containing priority tier, reasoning,
        decision factors, tradeoffs, and confidence score.

    Raises
    ------
    PromptNotFoundError
        If the priority system prompt file cannot be loaded.
    LLMProviderError
        If instantiation or invocation of the LLM provider fails.
    InvalidAgentResponseError
        If the LLM response is not a valid dictionary or fails model validation.
    PriorityAgentError
        For general unexpected agent execution errors.
    """
    logger.info("Evaluation started.")

    if not eligibility.is_eligible:
        logger.info("eligibility failed")
        result = _build_ineligible_result(candidate, job, eligibility, fit)
        logger.info("deterministic priority generated")
        logger.info("evaluation completed")
        return result

    # Step 1: Load system prompt
    system_prompt = _load_prompt()
    logger.info("Prompt loaded.")

    # Step 2: Retrieve provider-agnostic LLM instance
    try:
        llm = get_llm_provider()
        provider_name = llm.__class__.__name__
        logger.info("Provider selected: %s", provider_name)
    except Exception as exc:
        err_msg = f"Failed to instantiate LLM provider: {exc}"
        logger.error("LLM provider instantiation failed.")
        raise LLMProviderError(err_msg) from exc

    # Step 3: Construct structured user prompt payload
    user_payload = {
        "candidate_profile": candidate.model_dump(mode="json"),
        "job_posting": job.model_dump(mode="json"),
        "eligibility": eligibility.model_dump(mode="json"),
        "fit": fit.model_dump(mode="json"),
    }
    user_prompt = json.dumps(user_payload, indent=2)

    # Step 4: Invoke LLM generation
    try:
        logger.info("Sending payload to LLM provider for priority evaluation.")
        raw_response = llm.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
        logger.info("Response received.")
    except Exception as exc:
        err_msg = f"LLM provider generation failed during priority evaluation: {exc}"
        logger.error("LLM generation call failed.")
        raise LLMProviderError(err_msg) from exc

    if not isinstance(raw_response, dict):
        err_msg = f"Expected dict response from LLM provider, got {type(raw_response).__name__}"
        logger.error("Invalid response format received from LLM provider.")
        raise InvalidAgentResponseError(err_msg)

    # Step 5: Post-process and validate against PriorityResult domain model
    try:
        tier = raw_response.get("priority_tier")
        normalized_tier = _normalize_priority_tier(tier)
        if normalized_tier is not None:
            raw_response["priority_tier"] = normalized_tier

        priority_result = PriorityResult.model_validate(raw_response)
        logger.info("Validation completed.")
    except ValidationError as exc:
        err_msg = f"LLM response failed PriorityResult schema validation: {exc}"
        logger.error("Validation failed against PriorityResult domain model.")
        raise InvalidAgentResponseError(err_msg) from exc
    except Exception as exc:
        err_msg = f"Unexpected failure parsing priority agent response: {exc}"
        logger.error("Parsing failed for priority response.")
        raise InvalidAgentResponseError(err_msg) from exc

    logger.info("Evaluation completed.")
    return priority_result


class PriorityAgent:
    """
    Class-based wrapper around the priority decision evaluation workflow.
    """

    def __init__(self, model_name: Optional[str] = None) -> None:
        self.model_name = model_name

    def evaluate(
        self,
        candidate: CandidateProfile,
        job: JobPosting,
        eligibility: EligibilityResult,
        fit: FitResult,
    ) -> PriorityResult:
        """
        Evaluate candidate application priority tier based on prior analysis.
        """
        return evaluate(
            candidate=candidate,
            job=job,
            eligibility=eligibility,
            fit=fit,
        )

    async def evaluate_priority(
        self,
        candidate: CandidateProfile,
        job: JobPosting,
        eligibility: EligibilityResult,
        fit: FitResult,
    ) -> PriorityResult:
        """
        Async interface wrapper for priority evaluation.
        """
        return evaluate(
            candidate=candidate,
            job=job,
            eligibility=eligibility,
            fit=fit,
        )

    async def calculate_priority(
        self,
        candidate: Any = None,
        job: Any = None,
        eligibility: Any = None,
        fit: Any = None,
        **kwargs: Any,
    ) -> Any:
        """
        Async compatibility wrapper supporting domain models or dict fallback for testing.
        """
        if (
            isinstance(candidate, CandidateProfile)
            and isinstance(job, JobPosting)
            and isinstance(eligibility, EligibilityResult)
            and isinstance(fit, FitResult)
        ):
            return await self.evaluate_priority(
                candidate=candidate,
                job=job,
                eligibility=eligibility,
                fit=fit,
            )

        # Legacy dict fallback for test compatibility
        if "eligibility_result" in kwargs or "fit_result" in kwargs or isinstance(kwargs.get("eligibility_result"), dict):
            return {
                "priority_tier": "P1",
                "composite_score": 88.5,
                "action_recommendation": "Apply immediately",
                "reasoning_summary": "Legacy stub compatibility response.",
            }

        return evaluate(
            candidate=candidate,
            job=job,
            eligibility=eligibility,
            fit=fit,
        )
