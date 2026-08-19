"""
Profile Validator Service for Opportunity IQ.

Provides a deterministic validation boundary that converts candidate profile dictionaries
(e.g., produced by resume_extractor) into validated CandidateProfile Pydantic models.
"""

import logging
import re
import uuid
from copy import deepcopy
from typing import Any, Dict

from pydantic import ValidationError

from app.models.candidate import CandidateProfile

logger = logging.getLogger(__name__)


class ProfileValidationError(Exception):
    """Base exception class for candidate profile validation errors."""

    pass


class InvalidCandidateProfileError(ProfileValidationError):
    """Raised when candidate profile data fails Pydantic schema validation."""

    pass


class EmptyCandidateProfileError(ProfileValidationError):
    """Raised when the input candidate profile dictionary is empty or None."""

    pass


def _ensure_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return value


def _normalize_date_string(value: Any) -> Any:
    if value is None:
        return None
    if not isinstance(value, str):
        return value

    trimmed = value.strip()
    if not trimmed:
        return None

    if re.fullmatch(r"\d{4}-\d{2}", trimmed):
        return f"{trimmed}-01"

    if re.fullmatch(r"\d{4}", trimmed):
        return f"{trimmed}-01-01"

    return trimmed


def _normalize_url(value: Any) -> Any:
    if value is None:
        return None
    if not isinstance(value, str):
        return value

    trimmed = value.strip()
    if not trimmed:
        return None

    if trimmed.startswith("http://") or trimmed.startswith("https://"):
        return trimmed

    return f"https://{trimmed}"


def _normalize_url_map(value: Any) -> Any:
    if value is None or not isinstance(value, dict):
        return value

    normalized = deepcopy(value)
    for key, url_value in list(normalized.items()):
        normalized_url = _normalize_url(url_value)
        if normalized_url is None:
            normalized.pop(key, None)
        else:
            normalized[key] = normalized_url
    return normalized


def _normalize_work_authorization(data: Any) -> Any:
    if data is None or not isinstance(data, dict):
        return data

    normalized = deepcopy(data)
    normalized["authorized_countries"] = _ensure_list(
        normalized.get("authorized_countries")
    )

    for key in ("status", "requires_sponsorship", "visa_type"):
        if normalized.get(key) == "":
            normalized[key] = None

    return normalized


def _normalize_personal_info(data: Any) -> Any:
    if data is None or not isinstance(data, dict):
        return data

    normalized = deepcopy(data)
    normalized["work_authorization"] = _normalize_work_authorization(
        normalized.get("work_authorization")
    )

    links = normalized.get("links")
    if isinstance(links, dict):
        links_copy = deepcopy(links)
        if links_copy.get("custom_links") is None:
            links_copy["custom_links"] = {}
        links_copy["github_url"] = _normalize_url(links_copy.get("github_url"))
        links_copy["linkedin_url"] = _normalize_url(links_copy.get("linkedin_url"))
        links_copy["portfolio_url"] = _normalize_url(links_copy.get("portfolio_url"))
        links_copy["twitter_url"] = _normalize_url(links_copy.get("twitter_url"))
        links_copy["custom_links"] = _normalize_url_map(links_copy.get("custom_links"))
        normalized["links"] = links_copy

    return normalized


def _normalize_education_entry(data: Any) -> Any:
    if data is None or not isinstance(data, dict):
        return data

    normalized = deepcopy(data)
    normalized["start_date"] = _normalize_date_string(normalized.get("start_date"))
    normalized["end_date"] = _normalize_date_string(normalized.get("end_date"))

    if normalized.get("honors") is None:
        normalized["honors"] = []

    return normalized


def _normalize_experience_entry(data: Any) -> Any:
    if data is None or not isinstance(data, dict):
        return data

    normalized = deepcopy(data)
    normalized["start_date"] = _normalize_date_string(normalized.get("start_date"))
    normalized["end_date"] = _normalize_date_string(normalized.get("end_date"))

    for key in ("responsibilities", "key_achievements", "technologies_used"):
        normalized[key] = _ensure_list(normalized.get(key))

    if normalized.get("employment_type") == "":
        normalized["employment_type"] = None

    return normalized


def _normalize_project_entry(data: Any) -> Any:
    if data is None or not isinstance(data, dict):
        return data

    normalized = deepcopy(data)
    normalized["description"] = normalized.get("description") or None
    normalized["url"] = _normalize_url(normalized.get("url"))
    normalized["repository_url"] = _normalize_url(normalized.get("repository_url"))
    normalized["start_date"] = _normalize_date_string(normalized.get("start_date"))
    normalized["end_date"] = _normalize_date_string(normalized.get("end_date"))

    for key in ("technologies_used", "highlights"):
        normalized[key] = _ensure_list(normalized.get(key))

    return normalized


def _normalize_skill_entry(data: Any) -> Any:
    if data is None or not isinstance(data, dict):
        return data

    normalized = deepcopy(data)
    for key in ("category", "proficiency"):
        if normalized.get(key) == "":
            normalized[key] = None
    return normalized


def _normalize_certification_entry(data: Any) -> Any:
    if data is None or not isinstance(data, dict):
        return data

    normalized = deepcopy(data)
    normalized["issuing_organization"] = normalized.get("issuing_organization") or None
    normalized["issue_date"] = _normalize_date_string(normalized.get("issue_date"))
    normalized["expiration_date"] = _normalize_date_string(
        normalized.get("expiration_date")
    )
    normalized["credential_id"] = normalized.get("credential_id") or None
    normalized["credential_url"] = _normalize_url(normalized.get("credential_url"))
    return normalized


def _normalize_candidate_profile_payload(data: dict) -> dict:
    normalized = deepcopy(data)

    candidate_id = normalized.get("candidate_id")
    if not isinstance(candidate_id, str) or not candidate_id.strip():
        normalized["candidate_id"] = uuid.uuid4().hex

    normalized["personal_info"] = _normalize_personal_info(normalized.get("personal_info"))
    normalized["education"] = [
        _normalize_education_entry(entry) for entry in _ensure_list(normalized.get("education"))
    ]
    normalized["experience"] = [
        _normalize_experience_entry(entry) for entry in _ensure_list(normalized.get("experience"))
    ]
    normalized["projects"] = [
        _normalize_project_entry(entry) for entry in _ensure_list(normalized.get("projects"))
    ]
    normalized["skills"] = [
        _normalize_skill_entry(entry) for entry in _ensure_list(normalized.get("skills"))
    ]
    normalized["certifications"] = [
        _normalize_certification_entry(entry)
        for entry in _ensure_list(normalized.get("certifications"))
    ]
    normalized["preferred_roles"] = _ensure_list(normalized.get("preferred_roles"))
    normalized["preferred_locations"] = _ensure_list(normalized.get("preferred_locations"))

    if normalized.get("salary_expectation") is None:
        normalized["salary_expectation"] = None

    if normalized.get("metadata") is None:
        normalized["metadata"] = {}

    return normalized


def validate_candidate_profile(data: dict) -> CandidateProfile:
    """
    Validate an extracted candidate profile dictionary and return
    a strongly typed CandidateProfile model.

    Parameters
    ----------
    data : dict
        Raw dictionary containing extracted candidate profile data.

    Returns
    -------
    CandidateProfile
        Validated Pydantic CandidateProfile domain model instance.

    Raises
    ------
    EmptyCandidateProfileError
        If the provided dictionary is None, empty, or not a dictionary.
    InvalidCandidateProfileError
        If validation against the CandidateProfile model fails.
    ProfileValidationError
        For unexpected validation errors.
    """
    if not isinstance(data, dict) or not data:
        err_msg = "Cannot validate candidate profile: Provided data dictionary is empty or invalid."
        logger.error(err_msg)
        raise EmptyCandidateProfileError(err_msg)

    logger.info("Starting candidate profile schema validation.")

    normalized_data = _normalize_candidate_profile_payload(data)

    try:
        profile = CandidateProfile.model_validate(normalized_data)
    except ValidationError as exc:
        err_msg = f"Candidate profile schema validation failed with {exc.error_count()} error(s)."
        logger.error(err_msg)
        raise InvalidCandidateProfileError(
            f"Candidate profile schema validation failed: {exc}"
        ) from exc
    except Exception as exc:
        err_msg = f"Unexpected error during candidate profile validation: {exc}"
        logger.error(err_msg)
        raise ProfileValidationError(err_msg) from exc

    logger.info("Candidate profile validation completed successfully.")
    return profile
