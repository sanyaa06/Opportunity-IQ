"""Development-only verification of one persisted job through real evaluation."""

from __future__ import annotations

import argparse
import logging
import re
import sys
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any, NoReturn
from urllib.parse import urlparse

from qdrant_client.http import models

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import settings
from app.db.models import Job
from app.db.session import get_session
from app.main import _build_candidate_factory, _create_evaluation_pipeline
from app.models.candidate import CandidateProfile
from app.models.evaluation import EvaluationReport
from app.models.job import JobPosting
from app.repositories.job_repository import JobRepository, RepositoryError
from app.services.scheduler import create_qdrant_client


@dataclass(frozen=True)
class JobChoice:
    """Persisted domain job and its deterministic verification ranking."""

    job: JobPosting
    provider: str
    orm_id: str
    provider_job_id: str
    canonical_url: str
    score: float
    reason: str


@dataclass(frozen=True)
class BranchEvidence:
    """Runtime evidence showing whether normal Fit and Priority paths ran."""

    fit_provider_called: bool
    priority_provider_called: bool


class _LifecycleCapture(logging.Handler):
    """Capture agent lifecycle messages without changing production execution."""

    def __init__(self) -> None:
        super().__init__()
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def _fail(stage: str, exc: Exception) -> NoReturn:
    """Print a compact failure diagnostic and terminate non-zero."""
    print("verification: failed")
    print(f"failing_stage: {stage}")
    print(f"error_type: {type(exc).__name__}")
    print(f"error: {exc}")
    raise SystemExit(1)


def _evaluation_stage(exc: Exception) -> str:
    """Identify the production evaluation stage from its chained error message."""
    message = str(exc).lower()
    for stage in ("eligibility", "fit", "priority"):
        if f"{stage} agent failed" in message:
            return stage
    if "persist" in message or "repository" in message:
        return "evaluation_persistence"
    if "report" in message:
        return "evaluation_report"
    return "evaluation_pipeline"


def _normalized_words(value: str | None) -> set[str]:
    """Return normalized meaningful words for deterministic comparisons."""
    return {
        word
        for word in re.findall(r"[a-z0-9+#.]+", (value or "").lower())
        if len(word) > 1
    }


def _candidate_experience_years(candidate: CandidateProfile) -> float:
    """Estimate explicit experience duration from persisted employment dates."""
    total_days = 0
    today = date.today()
    for experience in candidate.experience:
        end_date = experience.end_date or today
        if end_date >= experience.start_date:
            total_days += (end_date - experience.start_date).days
    return total_days / 365.25


def _rank_job(candidate: CandidateProfile, job: JobPosting) -> tuple[float, str]:
    """Score a persisted job using only deterministic candidate and job fields."""
    score = 0.0
    reasons: list[str] = []
    candidate_years = _candidate_experience_years(candidate)

    if job.min_years_experience is None:
        score += 20
        reasons.append("no explicit minimum experience")
    elif job.min_years_experience <= candidate_years:
        score += 20
        reasons.append("minimum experience is within explicit work history")
    else:
        score -= min((job.min_years_experience - candidate_years) * 10, 40)
        reasons.append("minimum experience exceeds explicit work history")

    title_words = _normalized_words(job.title)
    if title_words & {"junior", "graduate", "trainee", "associate", "entry"}:
        score += 15
        reasons.append("entry-level title signal")
    if title_words & {"senior", "lead", "principal", "staff", "manager", "director"}:
        score -= 15
        reasons.append("senior title signal")

    candidate_skills = {
        skill.name.strip().lower() for skill in candidate.skills if skill.name.strip()
    }
    requirement_texts = [*job.required_skills]
    requirement_texts.extend(
        requirement.description
        for requirement in job.requirements
        if requirement.is_mandatory
    )
    matching_skills = {
        skill
        for skill in candidate_skills
        if any(skill in requirement.lower() for requirement in requirement_texts)
    }
    if matching_skills:
        score += min(len(matching_skills) * 8, 32)
        reasons.append(f"{len(matching_skills)} explicit required-skill overlaps")
    elif not requirement_texts:
        score += 5
        reasons.append("no explicit structured skill requirements")

    if job.required_education is None:
        score += 8
        reasons.append("no explicit education constraint")
    else:
        education_words = _normalized_words(job.required_education)
        candidate_education_words: set[str] = set()
        for education in candidate.education:
            candidate_education_words.update(
                _normalized_words(f"{education.degree} {education.field_of_study}")
            )
        if education_words & candidate_education_words:
            score += 8
            reasons.append("education wording overlaps persisted education")

    location_words = _normalized_words(job.location)
    preferred_location_words = _normalized_words(candidate.personal_info.location)
    for location in candidate.preferred_locations:
        preferred_location_words.update(_normalized_words(location))
    if "remote" in location_words:
        score += 10
        reasons.append("remote location")
    elif location_words & preferred_location_words:
        score += 8
        reasons.append("location overlaps persisted preferences")

    return score, "; ".join(reasons) or "few explicit hard constraints"


def _choice_from_orm(
    repository: JobRepository,
    persisted_job: Job,
) -> JobChoice:
    """Reconstruct one persisted ORM job without ranking it."""
    job_posting = repository.to_job_posting(persisted_job)
    return JobChoice(
        job=job_posting,
        provider=persisted_job.provider,
        orm_id=str(persisted_job.id),
        provider_job_id=persisted_job.provider_job_id,
        canonical_url=persisted_job.canonical_url,
        score=0,
        reason="",
    )


def _url_host(value: Any) -> str:
    """Return a normalized hostname for a URL-like value."""
    if value is None:
        return ""
    return (urlparse(str(value)).hostname or "").lower()


def _is_synthetic_job(persisted_job: Job, job: JobPosting) -> bool:
    """Identify obvious persisted test fixtures without hardcoding a real job ID."""
    urls = [
        persisted_job.canonical_url,
        persisted_job.application_url,
        job.application_url,
        job.source_info.original_url if job.source_info else None,
    ]
    hosts = {_url_host(value) for value in urls}
    if any(
        host in {"example", "example.com", "example.net", "example.org"}
        or host.endswith((".example.com", ".example.net", ".example.org"))
        for host in hosts
        if host
    ):
        return True

    identifiers = {str(persisted_job.provider_job_id), str(job.job_id)}
    if any(
        re.fullmatch(r"provider-\d+", identifier, re.IGNORECASE)
        for identifier in identifiers
    ):
        return True

    if job.company_name.strip().lower() in {"data co", "example co", "ai labs"}:
        return True
    return bool(
        re.fullmatch(r"t\d+", job.title.strip(), re.IGNORECASE)
        or job.title.strip().lower() in {"test job", "sample job", "legacy job"}
    )


def _has_indexed_chunks(vector_store: Any, persisted_job_id: str) -> bool:
    """Check Qdrant for at least one chunk owned by the persisted ORM job ID."""
    result = vector_store.count(
        collection_name=settings.QDRANT_COLLECTION_NAME,
        count_filter=models.Filter(
            must=[
                models.FieldCondition(
                    key="job_id",
                    match=models.MatchValue(value=str(persisted_job_id)),
                )
            ]
        ),
        exact=True,
    )
    return int(result.count) > 0


def _rank_choice(candidate: CandidateProfile, choice: JobChoice) -> JobChoice:
    """Apply deterministic eligibility-likelihood ranking to a filtered job."""
    score, reason = _rank_job(candidate, choice.job)
    return replace(choice, score=score, reason=reason)


def _select_job(
    candidate: CandidateProfile,
    requested_job_id: str | None,
    vector_store: Any | None = None,
) -> JobChoice:
    """Select one reconstructable, real, indexed persisted job."""
    configured_vector_store = (
        vector_store if vector_store is not None else create_qdrant_client()
    )
    choices: list[JobChoice] = []
    page = 1
    page_size = 100
    with get_session() as session:
        repository = JobRepository(session)
        while True:
            persisted_jobs = repository.get_jobs_by_filters(
                status=None,
                page=page,
                limit=page_size,
            )
            if not isinstance(persisted_jobs, list) or not persisted_jobs:
                break
            for persisted_job in persisted_jobs:
                try:
                    choice = _choice_from_orm(repository, persisted_job)
                except RepositoryError as exc:
                    print(
                        f"skipped_invalid_job: {persisted_job.id} "
                        f"({type(exc).__name__})"
                    )
                    continue
                identifiers = {
                    choice.job.job_id,
                    choice.orm_id,
                    choice.provider_job_id,
                }
                if requested_job_id is not None and requested_job_id not in identifiers:
                    continue
                if _is_synthetic_job(persisted_job, choice.job):
                    if requested_job_id is not None:
                        raise RuntimeError(
                            f"Persisted job {choice.orm_id} is an excluded synthetic/test row"
                        )
                    print(f"skipped_synthetic_job: {choice.orm_id}")
                    continue
                if not _has_indexed_chunks(configured_vector_store, choice.orm_id):
                    if requested_job_id is not None:
                        raise RuntimeError(
                            f"Persisted job {choice.orm_id} has no indexed Qdrant chunks"
                        )
                    print(f"skipped_unindexed_job: {choice.orm_id}")
                    continue
                if requested_job_id is not None:
                    return replace(choice, reason="explicit --job-id selection")
                choices.append(_rank_choice(candidate, choice))
            if len(persisted_jobs) < page_size:
                break
            page += 1

    if requested_job_id is not None:
        raise RuntimeError(f"No persisted job matched --job-id {requested_job_id!r}")
    if not choices:
        raise RuntimeError(
            "No reconstructable, non-synthetic persisted job with indexed Qdrant chunks was found"
        )
    return sorted(
        choices,
        key=lambda choice: (
            not _is_naukri_job_by_choice(choice),
            -choice.score,
            choice.job.job_id,
        ),
    )[0]


def _is_naukri_job_by_choice(choice: JobChoice) -> bool:
    """Return whether a reconstructed choice has a normalized Naukri source URL."""
    urls = [
        choice.canonical_url,
        choice.job.application_url,
        choice.job.source_info.original_url if choice.job.source_info else None,
    ]
    return any(
        host == "naukri.com" or host.endswith(".naukri.com")
        for host in map(_url_host, urls)
    ) or choice.provider.strip().lower() == "naukri"


def _evaluate_with_branch_evidence(
    candidate: CandidateProfile,
    job: JobPosting,
    persisted_job_id: str,
    vector_store: Any | None = None,
) -> tuple[EvaluationReport, BranchEvidence]:
    """Run production evaluation and capture real agent lifecycle branch evidence."""
    pipeline = _create_evaluation_pipeline(vector_store=vector_store)
    fit_capture = _LifecycleCapture()
    priority_capture = _LifecycleCapture()
    fit_logger = logging.getLogger("app.agents.fit")
    priority_logger = logging.getLogger("app.agents.priority")
    original_fit_level = fit_logger.level
    original_priority_level = priority_logger.level
    fit_logger.setLevel(logging.INFO)
    priority_logger.setLevel(logging.INFO)
    fit_logger.addHandler(fit_capture)
    priority_logger.addHandler(priority_capture)
    try:
        report = pipeline.evaluate_job(
            candidate,
            job,
            persisted_job_id=persisted_job_id,
        )
    finally:
        fit_logger.removeHandler(fit_capture)
        priority_logger.removeHandler(priority_capture)
        fit_logger.setLevel(original_fit_level)
        priority_logger.setLevel(original_priority_level)
    return report, BranchEvidence(
        fit_provider_called=any(
            message.startswith("LLM provider selected:")
            for message in fit_capture.messages
        ),
        priority_provider_called=any(
            message.startswith("Provider selected:")
            for message in priority_capture.messages
        ),
    )


def _print_job_diagnostic(choice: JobChoice) -> None:
    """Print compact non-sensitive selection diagnostics."""
    job = choice.job
    source_platform = job.source_info.platform if job.source_info else None
    source = getattr(source_platform, "value", source_platform) or choice.provider
    minimum_experience = (
        str(job.min_years_experience)
        if job.min_years_experience is not None
        else "not specified"
    )
    print(f"model: {settings.MODEL_NAME}")
    print(f"job_id: {job.job_id}")
    print(f"title: {job.title}")
    print(f"company: {job.company_name}")
    print(f"location: {job.location}")
    print(f"minimum_experience: {minimum_experience}")
    print(f"source_provider: {source}")
    print(f"selection_reason: {choice.reason}")


def _print_result(report: EvaluationReport, evidence: BranchEvidence) -> None:
    """Print branch evidence and the non-sensitive evaluation outcome."""
    priority_tier = report.priority.priority_tier.value if report.priority else "unavailable"
    fit_path = "normal live path" if evidence.fit_provider_called else "ineligible shortcut"
    priority_path = (
        "normal live path" if evidence.priority_provider_called else "ineligible shortcut"
    )
    fully_verified = (
        report.eligibility.is_eligible
        and evidence.fit_provider_called
        and evidence.priority_provider_called
        and report.priority is not None
    )

    print(f"eligibility_is_eligible: {report.eligibility.is_eligible}")
    print(f"eligibility_summary: {report.eligibility.reasoning_summary}")
    print(f"fit_path: {fit_path}")
    print("fit_score: not_applicable (qualitative fit schema)")
    print(f"fit_summary: {report.fit.reasoning_summary}")
    print(f"priority_path: {priority_path}")
    print(f"priority_tier: {priority_tier}")
    print(f"overall_decision: {report.overall_decision}")
    print(f"confidence_score: {report.confidence_score}")
    if fully_verified:
        print("FULL THREE-AGENT LIVE PATH VERIFIED")
    else:
        print("FULL THREE-AGENT LIVE PATH NOT VERIFIED")
        if not report.eligibility.is_eligible:
            print("reason: selected job was found ineligible; Fit and Priority used shortcuts")
        else:
            print("reason: normal Fit or Priority provider execution was not observed")


def _parse_args() -> argparse.Namespace:
    """Parse development verification options."""
    parser = argparse.ArgumentParser(
        description="Evaluate exactly one persisted job through the production pipeline."
    )
    parser.add_argument(
        "--job-id",
        help="Persisted ORM, provider, or normalized JobPosting identifier to evaluate.",
    )
    return parser.parse_args()


def main() -> None:
    """Evaluate exactly one persisted job with the production candidate and pipeline."""
    args = _parse_args()
    candidate_factory = _build_candidate_factory()
    try:
        candidate = candidate_factory()
    except Exception as exc:
        _fail("candidate_loading", exc)
    if candidate is None:
        _fail("candidate_loading", RuntimeError("No persisted candidate was found"))

    try:
        qdrant_client = create_qdrant_client()
        choice = _select_job(candidate, args.job_id, vector_store=qdrant_client)
    except Exception as exc:
        _fail("job_selection", exc)

    _print_job_diagnostic(choice)
    try:
        report, evidence = _evaluate_with_branch_evidence(
            candidate,
            choice.job,
            choice.orm_id,
            vector_store=qdrant_client,
        )
    except Exception as exc:
        _fail(_evaluation_stage(exc), exc)
    _print_result(report, evidence)


if __name__ == "__main__":
    main()
