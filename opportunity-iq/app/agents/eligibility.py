"""
Eligibility Agent for Opportunity IQ.

Evaluates whether a candidate satisfies mandatory hard constraints of a job posting
(e.g., required skills, minimum years of experience, education, work authorization,
location/country restrictions, workplace type, and employment type).

The Eligibility Agent uses LLM-based reasoning via a provider-agnostic interface
to produce structured EligibilityResult domain models without performing ranking,
resume rewriting, or prioritization.
"""

import json
import logging
from numbers import Real
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, StrictBool, StrictStr, ValidationError

from app.llm import get_llm_provider
from app.models.candidate import CandidateProfile
from app.models.evaluation import EligibilityResult
from app.models.job import JobPosting

logger = logging.getLogger(__name__)

# Path to the eligibility prompt template file relative to this agent module
PROMPT_FILE_PATH = (
    Path(__file__).resolve().parent / "prompts" / "eligibility.md"
)

SCHEMA_REPAIR_INSTRUCTION = (
    "Your previous generation violated the eligibility transport schema. "
    "Return exactly one JSON object with is_eligible, evaluated_constraints, "
    "and reasoning_summary. Include every required constraint field, use [] "
    "when no constraints are evaluated, and never return null."
)


ELIGIBILITY_TRANSPORT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "is_eligible": {"type": "boolean"},
        "evaluated_constraints": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "criterion_name": {"type": "string"},
                    "required_value": {"type": "string"},
                    "candidate_value": {"type": "string"},
                    "passed": {"type": "boolean"},
                    "severity": {
                        "type": "string",
                        "enum": ["blocker", "warning", "info"],
                    },
                    "notes": {"type": "string"},
                },
                "required": [
                    "criterion_name",
                    "required_value",
                    "candidate_value",
                    "passed",
                    "severity",
                    "notes",
                ],
                "additionalProperties": False,
            },
        },
        "reasoning_summary": {"type": "string"},
    },
    "required": ["is_eligible", "evaluated_constraints", "reasoning_summary"],
    "additionalProperties": False,
}


class _ConstraintTransport(BaseModel):
    """Strict internal representation of one generated constraint."""

    model_config = ConfigDict(extra="forbid")

    criterion_name: StrictStr
    required_value: StrictStr
    candidate_value: StrictStr
    passed: StrictBool
    severity: Literal["blocker", "warning", "info"]
    notes: StrictStr


class _EligibilityTransport(BaseModel):
    """Strict internal representation of Groq eligibility output."""

    model_config = ConfigDict(extra="forbid")

    is_eligible: StrictBool
    evaluated_constraints: list[_ConstraintTransport]
    reasoning_summary: StrictStr


class EligibilityAgentError(Exception):
    """Base exception class for all Eligibility Agent errors."""

    pass


class PromptNotFoundError(EligibilityAgentError):
    """Raised when the eligibility system prompt file cannot be loaded."""

    pass


class LLMProviderError(EligibilityAgentError):
    """Raised when instantiation or invocation of the LLM provider fails."""

    pass


class InvalidAgentResponseError(EligibilityAgentError):
    """Raised when the LLM response cannot be validated against the EligibilityResult schema."""

    pass


def _load_prompt() -> str:
    """
    Load the system prompt for the Eligibility Agent from the prompt file.

    Returns
    -------
    str
        Content of the eligibility system prompt.

    Raises
    ------
    PromptNotFoundError
        If the prompt file does not exist, is not a file, or is empty.
    """
    if not PROMPT_FILE_PATH.exists() or not PROMPT_FILE_PATH.is_file():
        err_msg = f"Eligibility system prompt file not found at path: {PROMPT_FILE_PATH}"
        logger.error("Failed to load prompt: File missing.")
        raise PromptNotFoundError(err_msg)

    try:
        content = PROMPT_FILE_PATH.read_text(encoding="utf-8").strip()
        if not content:
            err_msg = f"Eligibility system prompt file is empty: {PROMPT_FILE_PATH}"
            logger.error("Failed to load prompt: File empty.")
            raise PromptNotFoundError(err_msg)

        logger.info("Eligibility system prompt loaded successfully.")
        return content
    except PromptNotFoundError:
        raise
    except Exception as exc:
        err_msg = f"Failed to read eligibility system prompt file at '{PROMPT_FILE_PATH}': {exc}"
        logger.error("Failed to load prompt: Read error occurred.")
        raise PromptNotFoundError(err_msg) from exc


def _normalize_constraint_formatting(raw_response: dict[str, Any]) -> dict[str, Any]:
    """Normalize documented, deterministic constraint formatting differences."""
    normalized = dict(raw_response)
    for collection_name in ("evaluated_constraints", "failed_constraints"):
        constraints = normalized.get(collection_name)
        if not isinstance(constraints, list):
            continue

        normalized_constraints: list[Any] = []
        for constraint in constraints:
            if not isinstance(constraint, dict):
                normalized_constraints.append(constraint)
                continue

            normalized_constraint = dict(constraint)
            for value_name in ("required_value", "candidate_value"):
                value = normalized_constraint.get(value_name)
                if isinstance(value, Real) and not isinstance(value, bool):
                    normalized_constraint[value_name] = str(value)

            if normalized_constraint.get("severity") == "informational":
                # Groq occasionally emits this documented alias for the schema's `info` value.
                normalized_constraint["severity"] = "info"
            normalized_constraints.append(normalized_constraint)

        normalized[collection_name] = normalized_constraints
    return normalized


def _response_diagnostic(raw_response: dict[str, Any]) -> dict[str, Any]:
    """Return a validation diagnostic with candidate evidence and secrets redacted."""
    sensitive_keys = {
        "api_key",
        "candidate_value",
        "notes",
        "reasoning_summary",
        "secret",
        "token",
    }

    def redact(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                key: "<redacted>" if key.lower() in sensitive_keys else redact(item)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [redact(item) for item in value]
        return value

    return redact(raw_response)


def _transport_to_domain_payload(raw_response: dict[str, Any]) -> dict[str, Any]:
    """Validate generated transport data and reconstruct deterministic aggregates."""
    transport = _EligibilityTransport.model_validate(raw_response)
    transport_payload = transport.model_dump(mode="json")
    evaluated_constraints = transport_payload["evaluated_constraints"]
    failed_constraints = [
        dict(constraint)
        for constraint in evaluated_constraints
        if constraint["passed"] is False
    ]
    pass_rate = (
        sum(constraint["passed"] is True for constraint in evaluated_constraints)
        / len(evaluated_constraints)
        if evaluated_constraints
        else 1.0
    )
    return {
        "is_eligible": transport_payload["is_eligible"],
        "pass_rate": pass_rate,
        "evaluated_constraints": evaluated_constraints,
        "failed_constraints": failed_constraints,
        "reasoning_summary": transport_payload["reasoning_summary"],
    }


def evaluate(
    candidate: CandidateProfile,
    job: JobPosting,
) -> EligibilityResult:
    """
    Evaluate whether a candidate satisfies the hard constraints of a job posting.

    Parameters
    ----------
    candidate : CandidateProfile
        Validated candidate profile domain model.
    job : JobPosting
        Validated normalized job posting domain model.

    Returns
    -------
    EligibilityResult
        Validated Pydantic model containing baseline eligibility determination,
        pass rate, evaluated constraints, failed constraints, and reasoning summary.

    Raises
    ------
    PromptNotFoundError
        If the eligibility system prompt file cannot be loaded.
    LLMProviderError
        If instantiation or invocation of the LLM provider fails.
    InvalidAgentResponseError
        If the LLM response is not a valid dictionary or fails model validation.
    EligibilityAgentError
        For general unexpected agent execution errors.
    """
    candidate_id = getattr(candidate, "candidate_id", "unknown_candidate")
    job_id = getattr(job, "job_id", "unknown_job")

    logger.info(
        "Eligibility evaluation started for candidate_id=%s, job_id=%s.",
        candidate_id,
        job_id,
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

    # Step 3: Construct structured user prompt payload
    user_payload = {
        "candidate_profile": candidate.model_dump(mode="json"),
        "job_posting": job.model_dump(mode="json"),
    }
    user_prompt = json.dumps(user_payload, indent=2)

    # Step 4: Invoke LLM generation
    try:
        logger.info("Sending payload to LLM provider for eligibility evaluation.")
        raw_response = llm.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=ELIGIBILITY_TRANSPORT_SCHEMA,
            schema_repair_instruction=SCHEMA_REPAIR_INSTRUCTION,
        )
        logger.info("LLM response received.")
    except Exception as exc:
        err_msg = f"LLM provider generation failed during eligibility evaluation: {exc}"
        logger.error("LLM generation call failed.")
        raise LLMProviderError(err_msg) from exc

    if not isinstance(raw_response, dict):
        err_msg = f"Expected dict response from LLM provider, got {type(raw_response).__name__}"
        logger.error("Invalid response format received from LLM provider.")
        raise InvalidAgentResponseError(err_msg)

    # Step 5: Validate transport and reconstruct deterministic domain fields
    try:
        domain_payload = _transport_to_domain_payload(raw_response)
        logger.debug("Eligibility transport validation succeeded.")
    except ValidationError as exc:
        logger.debug(
            "Eligibility transport validation failed: %s",
            json.dumps(_response_diagnostic(raw_response), sort_keys=True),
        )
        raise InvalidAgentResponseError(
            f"LLM response failed eligibility transport validation: {exc}"
        ) from exc

    # Step 6: Preserve safe formatting normalization and validate the domain model
    normalized_response = _normalize_constraint_formatting(domain_payload)
    try:
        eligibility_result = EligibilityResult.model_validate(normalized_response)
        logger.info("Response validation successful against EligibilityResult schema.")
    except ValidationError as exc:
        logger.debug(
            "Eligibility final domain validation failed: %s",
            json.dumps(_response_diagnostic(normalized_response), sort_keys=True),
        )
        err_msg = f"LLM response failed EligibilityResult schema validation: {exc}"
        logger.error("Validation failed against EligibilityResult domain model.")
        raise InvalidAgentResponseError(err_msg) from exc
    except Exception as exc:
        err_msg = f"Unexpected failure parsing eligibility agent response: {exc}"
        logger.error("Parsing failed for eligibility response.")
        raise InvalidAgentResponseError(err_msg) from exc

    logger.info(
        "Eligibility evaluation completed for candidate_id=%s, job_id=%s (is_eligible=%s, pass_rate=%.2f).",
        candidate_id,
        job_id,
        eligibility_result.is_eligible,
        eligibility_result.pass_rate,
    )

    return eligibility_result


class EligibilityAgent:
    """
    Class-based wrapper around the eligibility evaluation workflow.
    """

    def __init__(self, model_name: Optional[str] = None) -> None:
        self.model_name = model_name

    def evaluate(
        self,
        candidate: CandidateProfile,
        job: JobPosting,
    ) -> EligibilityResult:
        """
        Evaluate candidate eligibility against job posting prerequisites.
        """
        return evaluate(candidate=candidate, job=job)

    async def evaluate_eligibility(
        self,
        candidate: CandidateProfile | None = None,
        job: JobPosting | None = None,
        **kwargs: Any,
    ) -> EligibilityResult | dict[str, Any]:
        """
        Async interface wrapper for evaluate.
        """
        candidate_data = kwargs.pop("candidate_data", None)
        job_data = kwargs.pop("job_data", None)

        if candidate is None:
            candidate = candidate_data
        if job is None:
            job = job_data

        if isinstance(candidate, dict) or isinstance(job, dict):
            return {
                "is_eligible": True,
                "pass_rate": 1.0,
                "reasoning_summary": "Legacy stub compatibility response.",
            }

        return evaluate(candidate=candidate, job=job)
