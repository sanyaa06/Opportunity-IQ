"""Job normalization service for OpportunityIQ."""

from __future__ import annotations

import logging
import re
import uuid
from copy import deepcopy
from datetime import date, datetime
from typing import Any, Dict, Iterable, Optional

from pydantic import ValidationError

from app.models.job import (
    ATSSourceInfo,
    ATSSourcePlatform,
    JobPosting,
    JobRequirement,
    SalaryPeriod,
    SalaryRange,
    WorkplaceType,
)
from app.utils.normalization import ensure_list, normalize_date_string, normalize_url

logger = logging.getLogger(__name__)


class JobNormalizationError(Exception):
    """Base exception for job normalization failures."""


class UnsupportedProviderError(JobNormalizationError):
    """Raised when a provider cannot be resolved for normalization."""


class MalformedJobPayloadError(JobNormalizationError):
    """Raised when raw job data is missing required fields or is malformed."""


_PROVIDER_ALIASES = {
    "naukri": ATSSourcePlatform.NAUKRI,
    "custom_url": ATSSourcePlatform.CUSTOM_URL,
    "greenhouse": ATSSourcePlatform.GREENHOUSE,
    "lever": ATSSourcePlatform.LEVER,
    "linkedin": ATSSourcePlatform.LINKEDIN,
    "workday": ATSSourcePlatform.WORKDAY,
    "manual_entry": ATSSourcePlatform.MANUAL_ENTRY,
}


def normalize_job(raw_job: dict, provider: Optional[str] = None) -> JobPosting:
    """Normalize a provider payload into a validated JobPosting model."""
    if not isinstance(raw_job, dict) or not raw_job:
        err_msg = "Raw job payload must be a non-empty dictionary."
        logger.error("Job normalization failed: %s", err_msg)
        raise MalformedJobPayloadError(err_msg)

    resolved_provider = _resolve_provider(raw_job, provider)
    logger.info("Normalization started for provider: %s", resolved_provider)

    try:
        normalized = _build_normalized_job(raw_job, resolved_provider)
        job = JobPosting.model_validate(normalized)
        logger.info("Validation succeeded for job_id: %s", job.job_id)
        return job
    except (MalformedJobPayloadError, UnsupportedProviderError):
        raise
    except ValidationError as exc:
        err_msg = f"Job posting schema validation failed with {exc.error_count()} error(s)."
        logger.error("Job normalization failed: %s", err_msg)
        raise JobNormalizationError(f"Job posting schema validation failed: {exc}") from exc
    except Exception as exc:
        err_msg = f"Unexpected error while normalizing job payload: {exc}"
        logger.error("Job normalization failed: %s", err_msg)
        raise JobNormalizationError(err_msg) from exc


def _resolve_provider(raw_job: dict, provider: Optional[str]) -> str:
    candidate_provider = provider
    if not candidate_provider:
        source_info = raw_job.get("source_info")
        if isinstance(source_info, dict):
            candidate_provider = source_info.get("platform")
        if not candidate_provider:
            metadata = raw_job.get("metadata")
            if isinstance(metadata, dict):
                candidate_provider = metadata.get("source_provider")
        if not candidate_provider:
            candidate_provider = raw_job.get("source")

    if not candidate_provider or not isinstance(candidate_provider, str):
        return "generic"

    provider_key = candidate_provider.strip().lower()
    if not provider_key:
        return "generic"

    return provider_key


def _build_normalized_job(raw_job: dict, provider: str) -> dict:
    title = _first_text(raw_job, ("title", "job_title")) or "Untitled Job"
    company = _first_text(raw_job, ("company", "company_name", "employer")) or "Unknown Company"
    location = _first_text(raw_job, ("location", "job_location")) or "Not Specified"
    raw_description = (
        _first_text(
            raw_job,
            ("raw_description", "description", "job_description", "jd", "description_preview"),
        )
        or f"{title} position at {company}."
    )

    external_job_id = _first_text(raw_job, ("job_id", "external_job_id"))
    job_id = external_job_id or f"{provider}_{uuid.uuid4().hex[:12]}"

    summary_url = normalize_url(
        _first_text(raw_job, ("url", "job_url", "original_url", "listing_url"))
    )
    application_url = normalize_url(
        _first_text(raw_job, ("application_url", "apply_url", "application_link"))
    )

    workplace_type = _normalize_workplace_type(
        _first_text(raw_job, ("workplace_type", "work_mode", "work_mode_type"))
        or _first_text(raw_job, ("mode",))
    )
    employment_type = _normalize_employment_type(
        _first_text(raw_job, ("employment_type", "job_type", "commitment"))
    )

    salary_range = _normalize_salary_range(
        raw_job.get("salary_range") or raw_job.get("salary") or raw_job.get("compensation")
    )
    experience_value, experience_text = _normalize_experience_range(
        raw_job.get("experience") or raw_job.get("experience_level") or raw_job.get("min_years_experience")
    )
    posted_date, posted_text = _normalize_posted_date(
        raw_job.get("posted") or raw_job.get("posted_date") or raw_job.get("posted_at")
    )

    responsibilities = _string_list(
        raw_job.get("responsibilities")
        or raw_job.get("key_responsibilities")
        or raw_job.get("responsibility")
        or raw_job.get("duties")
    )
    requirements = _normalize_requirements(
        raw_job.get("requirements") or raw_job.get("job_requirements") or []
    )
    required_skills = _string_list(
        raw_job.get("required_skills") or raw_job.get("skills") or []
    )
    preferred_skills = _string_list(raw_job.get("preferred_skills") or [])

    source_platform = _resolve_source_platform(provider)
    original_url = summary_url
    if original_url is None and application_url is not None:
        original_url = application_url

    metadata = deepcopy(raw_job.get("metadata") or {})
    metadata.setdefault("source_provider", provider)
    if posted_text is not None:
        metadata["posted_text"] = posted_text
    if experience_text is not None:
        metadata["experience_text"] = experience_text
    if raw_job.get("salary") is not None:
        metadata["salary_text"] = raw_job.get("salary")
    if raw_job.get("source") is not None:
        metadata["raw_source"] = raw_job.get("source")

    normalized = {
        "job_id": str(job_id),
        "title": title.strip(),
        "company_name": company.strip(),
        "department": _first_text(raw_job, ("department", "team")),
        "location": location.strip(),
        "workplace_type": workplace_type,
        "employment_type": employment_type,
        "salary_range": salary_range,
        "raw_description": raw_description.strip(),
        "clean_description": _first_text(raw_job, ("clean_description", "description_text")),
        "key_responsibilities": responsibilities,
        "requirements": requirements,
        "required_skills": required_skills,
        "preferred_skills": preferred_skills,
        "min_years_experience": experience_value,
        "required_education": _first_text(raw_job, ("required_education", "education")),
        "application_url": application_url,
        "posted_date": posted_date,
        "source_info": {
            "platform": source_platform,
            "external_job_id": str(external_job_id) if external_job_id else str(job_id),
            "original_url": original_url,
        },
        "is_active": bool(raw_job.get("is_active", True)),
        "metadata": metadata,
    }

    return _normalize_url_fields(normalized)


def _resolve_source_platform(provider: str) -> ATSSourcePlatform:
    resolved = _PROVIDER_ALIASES.get(provider, None)
    if resolved is not None:
        return resolved
    try:
        return ATSSourcePlatform(provider)
    except ValueError:
        return ATSSourcePlatform.CUSTOM_URL


def _normalize_url_fields(job_data: dict) -> dict:
    normalized = deepcopy(job_data)
    normalized["application_url"] = normalize_url(normalized.get("application_url"))

    source_info = normalized.get("source_info")
    if isinstance(source_info, dict):
        source_info = deepcopy(source_info)
        source_info["original_url"] = normalize_url(source_info.get("original_url"))
        normalized["source_info"] = source_info

    return normalized


def _parse_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip().replace(",", "")
    if not text:
        return None

    match = re.search(r"\d+(?:\.\d+)?", text)
    if not match:
        return None

    try:
        return float(match.group(0))
    except ValueError:
        return None


def _first_text(raw_job: dict, keys: Iterable[str]) -> Optional[str]:
    for key in keys:
        value = raw_job.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if value is not None and not isinstance(value, (dict, list)):
            text = str(value).strip()
            if text:
                return text
    return None


def _string_list(value: Any) -> list[str]:
    items = ensure_list(value)
    if not isinstance(items, list):
        if isinstance(items, str):
            items = [items]
        else:
            return []

    results: list[str] = []
    for item in items:
        if isinstance(item, str):
            cleaned = item.strip()
            if cleaned:
                results.append(cleaned)
        elif item is not None:
            cleaned = str(item).strip()
            if cleaned:
                results.append(cleaned)
    return results


def _normalize_requirements(value: Any) -> list[JobRequirement]:
    items = ensure_list(value)
    if not isinstance(items, list):
        items = [items]

    requirements: list[JobRequirement] = []
    for item in items:
        if item is None:
            continue
        if isinstance(item, JobRequirement):
            requirements.append(item)
            continue
        if isinstance(item, dict):
            description = _first_text(item, ("description", "text", "value"))
            if not description:
                continue
            payload = {
                "category": _first_text(item, ("category",)) or "General",
                "description": description,
                "is_mandatory": bool(item.get("is_mandatory", True)),
                "min_years_experience": _parse_float(item.get("min_years_experience")),
            }
            requirements.append(JobRequirement.model_validate(payload))
            continue
        text = str(item).strip()
        if text:
            requirements.append(
                JobRequirement.model_validate({"description": text, "category": "General"})
            )
    return requirements


def _normalize_workplace_type(value: Any) -> Optional[WorkplaceType]:
    text = _first_text({"value": value}, ("value",))
    if not text:
        return None
    lowered = text.lower()
    if any(token in lowered for token in ("remote", "work from home", "wfh")):
        return WorkplaceType.REMOTE
    if any(token in lowered for token in ("hybrid", "mix", "partial remote")):
        return WorkplaceType.HYBRID
    if any(token in lowered for token in ("onsite", "on-site", "office", "in office")):
        return WorkplaceType.ONSITE
    return None


def _normalize_employment_type(value: Any) -> Optional[str]:
    text = _first_text({"value": value}, ("value",))
    if not text:
        return None
    lowered = text.lower()
    if any(token in lowered for token in ("full time", "full-time", "permanent", "fte")):
        return "full_time"
    if any(token in lowered for token in ("part time", "part-time")):
        return "part_time"
    if any(token in lowered for token in ("contract", "contractual", "consultant")):
        return "contract"
    if any(token in lowered for token in ("intern", "internship")):
        return "internship"
    if any(token in lowered for token in ("freelance", "freelancer")):
        return "freelance"
    return None


def _normalize_salary_range(value: Any) -> Optional[SalaryRange]:
    if value is None:
        return None
    if isinstance(value, SalaryRange):
        return value

    if isinstance(value, dict):
        min_salary = _parse_float(value.get("min_salary") or value.get("min"))
        max_salary = _parse_float(value.get("max_salary") or value.get("max"))
        currency = _first_text(value, ("currency",)) or "USD"
        period = _normalize_salary_period(_first_text(value, ("period",)))
        if min_salary is None and max_salary is None:
            return None
        return SalaryRange(
            min_salary=min_salary,
            max_salary=max_salary,
            currency=currency,
            period=period or SalaryPeriod.YEARLY,
        )

    text = str(value).strip()
    if not text:
        return None

    normalized = text.lower()
    if any(token in normalized for token in ("not disclosed", "undisclosed", "hidden", "confidential")):
        return None
    if any(token in normalized for token in ("year", "years", "exp", "experience")) and not re.search(
        r"(\blpa\b|\blakh(?:s)?\b|\binr\b|₹|\brs\.?\b|\$|\busd\b|\bctc\b|\bsalary\b|/yr|per annum)", normalized
    ):
        return None

    period = _normalize_salary_period(normalized)
    terms = re.split(r"\s*(?:-|–|—|\bto\b)\s*", normalized)
    currency = "INR" if (
        re.search(r"(\binr\b|₹|\brs\.?\b|\blpa\b|\blakh(?:s)?\b|\b(?:lac|lakh)(?:s)?\b|\bpa\b|/yr\b|per annum)", normalized)
        and not re.search(r"(\$|\busd\b)", normalized)
    ) or any(_term_looks_like_absolute_inr(term) for term in terms) else "USD"
    term_values: list[float] = []
    explicit_multipliers = [
        _salary_term_multiplier(term)
        for term in terms
        if term.strip() and _salary_term_multiplier(term) is not None
    ]
    explicit_unit_multiplier = None
    for multiplier in explicit_multipliers:
        if multiplier != 1.0:
            explicit_unit_multiplier = multiplier
            break

    for term in terms:
        term = term.strip()
        if not term:
            continue

        multiplier = _salary_term_multiplier(term)
        if multiplier is None:
            if explicit_unit_multiplier is not None and not _term_looks_like_absolute_inr(term):
                multiplier = explicit_unit_multiplier
            else:
                multiplier = 1.0
        elif multiplier == 1.0 and _term_has_currency_only(term) and explicit_unit_multiplier is not None:
            multiplier = explicit_unit_multiplier

        number = _parse_float(term.replace(",", ""))
        if number is None:
            continue
        term_values.append(number * multiplier)

    if not term_values:
        return None

    if len(term_values) == 1:
        min_salary = max_salary = term_values[0]
    else:
        min_salary = min(term_values)
        max_salary = max(term_values)

    return SalaryRange(
        min_salary=min_salary,
        max_salary=max_salary,
        currency=currency,
        period=period or SalaryPeriod.YEARLY,
    )


def _salary_term_multiplier(term: str) -> Optional[float]:
    term = term.lower()
    if re.search(r"\blpa\b|\b(?:lakh|lac)(?:s)?\b", term):
        return 100000.0
    if re.search(r"\b\d+(?:\.\d+)?\s*k\b|\bthousand\b", term):
        return 1000.0
    if re.search(r"\b\d+(?:\.\d+)?\s*m\b|\bmillion\b", term):
        return 1000000.0
    if re.search(r"(\binr\b|₹|\brs\.?\b)", term):
        return 1.0
    return None


def _term_looks_like_absolute_inr(term: str) -> bool:
    lowered = term.lower()
    if "," in term:
        return True
    if re.search(r"(\binr\b|₹|\brs\.?\b)", lowered) and not re.search(r"\blpa\b|\b(?:lakh|lac)(?:s)?\b|\bk\b|\bthousand\b|\bm\b|\bmillion\b", lowered):
        return True
    return False


def _term_has_currency_only(term: str) -> bool:
    lowered = term.lower()
    if re.search(r"(₹|\binr\b|\brs\.?\b)", lowered) and not re.search(r"\blpa\b|\b(?:lakh|lac)(?:s)?\b|\bk\b|\bthousand\b|\bm\b|\bmillion\b", lowered):
        return True
    return False


def _normalize_salary_period(value: Any) -> Optional[SalaryPeriod]:
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    if any(token in text for token in ("hour", "/hr", "per hour")):
        return SalaryPeriod.HOURLY
    if any(token in text for token in ("month", "/mo", "monthly")):
        return SalaryPeriod.MONTHLY
    return SalaryPeriod.YEARLY


def _normalize_experience_range(value: Any) -> tuple[Optional[float], Optional[str]]:
    if value is None:
        return None, None
    if isinstance(value, (int, float)):
        return float(value), str(value)

    text = str(value).strip()
    if not text:
        return None, None

    lowered = text.lower()
    match = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to|–|—)\s*(\d+(?:\.\d+)?)", lowered)
    if match:
        return float(match.group(1)), text

    match = re.search(r"(\d+(?:\.\d+)?)\s*\+", lowered)
    if match:
        return float(match.group(1)), text

    match = re.search(r"(\d+(?:\.\d+)?)", lowered)
    if match:
        return float(match.group(1)), text

    return None, text


def _normalize_posted_date(value: Any) -> tuple[Optional[date], Optional[str]]:
    if value is None:
        return None, None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value, value.isoformat()
    if isinstance(value, datetime):
        return value.date(), value.date().isoformat()

    text = str(value).strip()
    if not text:
        return None, None

    normalized = normalize_date_string(text)
    if isinstance(normalized, str):
        try:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", normalized):
                return date.fromisoformat(normalized), text
            if re.fullmatch(r"\d{4}-\d{2}", normalized):
                return date.fromisoformat(f"{normalized}-01"), text
            if re.fullmatch(r"\d{4}", normalized):
                return date.fromisoformat(f"{normalized}-01-01"), text
        except ValueError:
            return None, text

    return None, text
