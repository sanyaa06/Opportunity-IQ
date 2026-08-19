"""
Tests for the JobRepository.
"""
import pytest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.db.models import Job, JobStatus
from app.models.evaluation import PriorityTier
from app.models.job import JobPosting
from app.repositories.job_repository import JobRepository, RepositoryError
from app.services.job_storage import JobStorageService


@pytest.fixture
def db_session():
    """Create an in-memory SQLite database session for testing."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def repo(db_session):
    return JobRepository(session=db_session)


def test_repository_save(repo):
    job = Job(
        provider="naukri",
        provider_job_id="123",
        canonical_url="https://naukri.com/123",
        title="Software Engineer",
        company="TechCorp"
    )
    saved_job = repo.save(job)
    assert saved_job.id is not None
    assert saved_job.status == JobStatus.NEW


def test_repository_find_by_canonical_url(repo):
    job = Job(
        provider="naukri",
        provider_job_id="123",
        canonical_url="https://naukri.com/123",
        title="Software Engineer",
        company="TechCorp"
    )
    repo.save(job)
    
    found = repo.find_by_canonical_url("https://naukri.com/123")
    assert found is not None
    assert found.title == "Software Engineer"
    
    missing = repo.find_by_canonical_url("https://naukri.com/999")
    assert missing is None


def test_repository_reconstructs_complete_job_posting_from_persisted_payload(repo):
    job_posting = JobPosting.model_validate({
        "job_id": "provider-facing-123",
        "title": "Senior Data Engineer",
        "company_name": "Data Co",
        "department": "Platform",
        "location": "Remote",
        "workplace_type": "remote",
        "employment_type": "full_time",
        "salary_range": {"min_salary": 120000, "max_salary": 160000, "currency": "USD"},
        "raw_description": "Build data platforms with Python and SQL.",
        "clean_description": "Build data platforms.",
        "key_responsibilities": ["Build pipelines"],
        "requirements": [{"category": "Language", "description": "Python", "min_years_experience": 5}],
        "required_skills": ["Python", "SQL"],
        "preferred_skills": ["Spark"],
        "min_years_experience": 5,
        "required_education": "Bachelor's degree",
        "application_url": "https://example.com/apply/123",
        "posted_date": "2026-08-15",
        "source_info": {
            "platform": "naukri",
            "external_job_id": "provider-facing-123",
            "original_url": "https://example.com/jobs/123",
            "scraped_at": "2026-08-15T10:00:00",
        },
        "is_active": True,
        "created_at": "2026-08-15T10:00:00",
        "metadata": {"source": "test"},
    })

    assert JobStorageService(repo).store_job(job_posting) == "NEW"
    persisted = repo.find_by_canonical_url("https://example.com/jobs/123")

    assert persisted is not None
    reconstructed = repo.to_job_posting(persisted)
    assert reconstructed.model_dump(mode="json") == job_posting.model_dump(mode="json")
    assert reconstructed.job_id == "provider-facing-123"
    assert str(persisted.id) != reconstructed.job_id
    assert reconstructed.raw_description == "Build data platforms with Python and SQL."
    assert reconstructed.requirements[0].description == "Python"


def test_repository_rejects_legacy_job_without_normalized_payload(repo):
    persisted = repo.save(Job(
        provider="naukri",
        provider_job_id="legacy-123",
        canonical_url="https://example.com/jobs/legacy-123",
        title="Legacy Job",
        company="Data Co",
    ))

    with pytest.raises(RepositoryError, match="cannot be evaluated safely"):
        repo.to_job_posting(persisted)


def test_repository_persists_evaluation_on_the_same_sqlalchemy_job_row(repo):
    persisted = repo.save(Job(
        provider="naukri",
        provider_job_id="provider-123",
        canonical_url="https://example.com/jobs/123",
        title="Data Engineer",
        company="Data Co",
    ))
    eligibility = MagicMock()
    eligibility.model_dump.return_value = {"is_eligible": True}
    fit = MagicMock()
    fit.model_dump.return_value = {"reasoning_summary": "Strong fit"}
    report = MagicMock()
    report.overall_decision = "APPLY"
    report.priority = SimpleNamespace(priority_tier=SimpleNamespace(value="P1"))
    report.eligibility = eligibility
    report.fit = fit
    report.evaluated_at = datetime(2026, 8, 15, 10, 0, 0)
    report.model_dump.return_value = {"job_id": "provider-123"}

    updated = repo.update_evaluation(persisted.id, report)

    assert updated is not None
    assert updated.id == persisted.id
    assert updated.status == JobStatus.ACTIVE
    assert updated.overall_decision == "APPLY"
    assert updated.priority == "P1"
    assert updated.evaluation_json == {"job_id": "provider-123"}


def test_repository_get_jobs_by_filters(repo):
    job1 = Job(provider="p1", provider_job_id="1", canonical_url="url1", title="A", company="TechCorp", status=JobStatus.ACTIVE, priority="P1", overall_decision="APPLY", location="Bengaluru")
    job2 = Job(provider="p1", provider_job_id="2", canonical_url="url2", title="B", company="OtherCorp", status=JobStatus.NEW, priority="P2", overall_decision="CONSIDER", location="Delhi")
    repo.save(job1)
    repo.save(job2)
    
    # Default is ACTIVE
    active_jobs = repo.get_jobs_by_filters()
    assert len(active_jobs) == 1
    assert active_jobs[0].title == "A"
    
    # Filter by priority
    p2_jobs = repo.get_jobs_by_filters(status=None, priority="P2")
    assert len(p2_jobs) == 1
    assert p2_jobs[0].title == "B"

    # Filter by company and location
    tech_bengaluru = repo.get_jobs_by_filters(status=None, company="Tech", location="Bengaluru")
    assert len(tech_bengaluru) == 1
    assert tech_bengaluru[0].title == "A"


def _evaluated_job(
    *,
    identifier: str,
    priority: str | None,
    confidence: float | None,
    evaluated_at: datetime,
    company: str = "Target Co",
) -> Job:
    evaluation_json = (
        {"confidence_score": confidence} if confidence is not None else None
    )
    return Job(
        provider="test",
        provider_job_id=identifier,
        canonical_url=f"https://jobs.test/{identifier}",
        title=identifier,
        company=company,
        status=JobStatus.ACTIVE,
        priority=priority,
        evaluation_json=evaluation_json,
        evaluated_at=evaluated_at,
    )


def test_default_order_uses_all_domain_priority_tiers_before_unknowns(repo):
    evaluated_at = datetime(2026, 8, 18, 10, 0, 0)
    jobs = [
        _evaluated_job(
            identifier=tier.value,
            priority=tier.value,
            confidence=0.5,
            evaluated_at=evaluated_at,
        )
        for tier in reversed(list(PriorityTier))
    ]
    jobs.extend(
        [
            _evaluated_job(
                identifier="unknown",
                priority="UNKNOWN",
                confidence=1.0,
                evaluated_at=evaluated_at,
            ),
            _evaluated_job(
                identifier="null",
                priority=None,
                confidence=1.0,
                evaluated_at=evaluated_at,
            ),
        ]
    )
    for job in jobs:
        repo.save(job)

    results = repo.get_jobs_by_filters(status=JobStatus.ACTIVE)

    assert [job.priority for job in results[:5]] == [
        PriorityTier.P0.value,
        PriorityTier.P1.value,
        PriorityTier.P2.value,
        PriorityTier.P3.value,
        PriorityTier.SKIP.value,
    ]
    assert {job.priority for job in results[5:]} == {"UNKNOWN", None}


def test_default_order_uses_confidence_then_evaluation_freshness(repo):
    older = datetime(2026, 8, 17, 10, 0, 0)
    newer = datetime(2026, 8, 18, 10, 0, 0)
    for job in (
        _evaluated_job(
            identifier="lower-confidence",
            priority=PriorityTier.P1.value,
            confidence=0.7,
            evaluated_at=newer,
        ),
        _evaluated_job(
            identifier="high-confidence-older",
            priority=PriorityTier.P1.value,
            confidence=0.9,
            evaluated_at=older,
        ),
        _evaluated_job(
            identifier="high-confidence-newer",
            priority=PriorityTier.P1.value,
            confidence=0.9,
            evaluated_at=newer,
        ),
    ):
        repo.save(job)

    results = repo.get_jobs_by_filters(status=JobStatus.ACTIVE)

    assert [job.title for job in results] == [
        "high-confidence-newer",
        "high-confidence-older",
        "lower-confidence",
    ]


def test_priority_order_applies_after_filters_and_before_pagination(repo):
    evaluated_at = datetime(2026, 8, 18, 10, 0, 0)
    for job in (
        _evaluated_job(
            identifier="skip-target",
            priority=PriorityTier.SKIP.value,
            confidence=1.0,
            evaluated_at=evaluated_at,
        ),
        _evaluated_job(
            identifier="p1-target",
            priority=PriorityTier.P1.value,
            confidence=0.5,
            evaluated_at=evaluated_at,
        ),
        _evaluated_job(
            identifier="p0-other-company",
            priority=PriorityTier.P0.value,
            confidence=1.0,
            evaluated_at=evaluated_at,
            company="Other Co",
        ),
    ):
        repo.save(job)

    first_page = repo.get_jobs_by_filters(
        status=JobStatus.ACTIVE,
        company="Target",
        page=1,
        limit=1,
        return_details=True,
    )
    second_page = repo.get_jobs_by_filters(
        status=JobStatus.ACTIVE,
        company="Target",
        page=2,
        limit=1,
        return_details=True,
    )

    assert first_page["total"] == 2
    assert first_page["items"][0].title == "p1-target"
    assert second_page["items"][0].title == "skip-target"


def test_explicit_company_and_priority_direction_override_default(repo):
    evaluated_at = datetime(2026, 8, 18, 10, 0, 0)
    for job in (
        _evaluated_job(
            identifier="p0-zulu",
            priority=PriorityTier.P0.value,
            confidence=1.0,
            evaluated_at=evaluated_at,
            company="Zulu",
        ),
        _evaluated_job(
            identifier="skip-alpha",
            priority=PriorityTier.SKIP.value,
            confidence=0.1,
            evaluated_at=evaluated_at,
            company="Alpha",
        ),
        _evaluated_job(
            identifier="unknown-beta",
            priority="UNKNOWN",
            confidence=1.0,
            evaluated_at=evaluated_at,
            company="Beta",
        ),
    ):
        repo.save(job)

    company_results = repo.get_jobs_by_filters(
        status=JobStatus.ACTIVE,
        sort_by="company",
        order="asc",
    )
    reverse_priority_results = repo.get_jobs_by_filters(
        status=JobStatus.ACTIVE,
        sort_by="priority_tier",
        order="desc",
    )

    assert [job.company for job in company_results] == ["Alpha", "Beta", "Zulu"]
    assert [job.priority for job in reverse_priority_results] == [
        PriorityTier.SKIP.value,
        PriorityTier.P0.value,
        "UNKNOWN",
    ]


def test_repository_mark_applied(repo):
    job = Job(provider="p", provider_job_id="1", canonical_url="u", title="T", company="C", status=JobStatus.ACTIVE)
    saved = repo.save(job)
    
    repo.mark_applied(saved.id)
    updated = repo.get_by_id(saved.id)
    assert updated.status == JobStatus.APPLIED
    assert updated.applied_at is not None


def test_repository_get_jobs_by_filters_include_archived(repo):
    active_job = Job(provider="p", provider_job_id="1", canonical_url="u1", title="Active", company="C", status=JobStatus.ACTIVE)
    archived_job = Job(provider="p", provider_job_id="2", canonical_url="u2", title="Archived", company="C", status=JobStatus.ARCHIVED)
    repo.save(active_job)
    repo.save(archived_job)

    default_results = repo.get_jobs_by_filters()
    assert len(default_results) == 1
    assert default_results[0].status == JobStatus.ACTIVE

    archived_results = repo.get_jobs_by_filters(include_archived=True)
    assert len(archived_results) == 2
    assert {job.status for job in archived_results} == {JobStatus.ACTIVE, JobStatus.ARCHIVED}


def test_repository_update_status_handles_dismissed(repo):
    job = Job(provider="p", provider_job_id="2", canonical_url="u2", title="T", company="C", status=JobStatus.ACTIVE)
    saved = repo.save(job)

    updated = repo.update_status(saved.id, "DISMISSED")
    assert updated is not None
    assert updated.status == JobStatus.ARCHIVED
    assert updated.archived_at is not None


def test_repository_get_dashboard_stats(repo):
    repo.save(Job(provider="p", provider_job_id="1", canonical_url="u1", title="T", company="C", status=JobStatus.NEW, priority="HIGH", overall_decision="APPLY"))
    repo.save(Job(provider="p", provider_job_id="2", canonical_url="u2", title="T", company="C", status=JobStatus.ACTIVE, priority="MEDIUM", overall_decision="CONSIDER"))
    repo.save(Job(provider="p", provider_job_id="3", canonical_url="u3", title="T", company="C", status=JobStatus.APPLIED, priority="LOW", overall_decision="PASS"))

    stats = repo.get_dashboard_stats()
    assert stats["total_jobs"] == 3
    assert stats["new_jobs"] == 1
    assert stats["active_jobs"] == 1
    assert stats["applied_jobs"] == 1
    assert stats["high_priority"] == 1
    assert stats["medium_priority"] == 1
    assert stats["low_priority"] == 1
    assert stats["apply_count"] == 1
    assert stats["consider_count"] == 1
    assert stats["pass_count"] == 1


def test_repository_search_sort_and_paginate(repo):
    repo.save(Job(provider="p", provider_job_id="1", canonical_url="u1", title="Python Engineer", company="Tech Corp", location="Bengaluru", status=JobStatus.ACTIVE, priority="HIGH", overall_decision="APPLY", posted_at=datetime(2024, 1, 1)))
    repo.save(Job(provider="p", provider_job_id="2", canonical_url="u2", title="Java Engineer", company="Other Corp", location="Delhi", status=JobStatus.ACTIVE, priority="LOW", overall_decision="CONSIDER", posted_at=datetime(2024, 1, 2)))
    repo.save(Job(provider="p", provider_job_id="3", canonical_url="u3", title="Go Engineer", company="Tech Corp", location="Mumbai", status=JobStatus.ACTIVE, priority="MEDIUM", overall_decision="PASS", posted_at=datetime(2024, 1, 3)))

    result = repo.get_jobs_by_filters(status=JobStatus.ACTIVE, company="Tech", search="Engineer", sort_by="company", order="asc", page=1, limit=1, return_details=True)
    assert result["items"][0].title == "Go Engineer"
    assert result["total"] == 2
    assert result["total"] == 2
    assert len(result["items"]) == 1
    assert result["items"][0].title == "Go Engineer"


def test_repository_archive_job(repo):
    job = Job(provider="p", provider_job_id="1", canonical_url="u2", title="T", company="C", status=JobStatus.ACTIVE)
    saved = repo.save(job)
    
    repo.archive_job(saved.id)
    updated = repo.get_by_id(saved.id)
    assert updated.status == JobStatus.ARCHIVED
    assert updated.archived_at is not None

def test_repository_archive_expired_jobs(repo):
    from datetime import datetime, timedelta
    
    # Active, recent -> keep
    job1 = Job(provider="p", provider_job_id="1", canonical_url="u1", title="T", company="C", status=JobStatus.ACTIVE, first_seen_at=datetime.utcnow() - timedelta(days=2))
    # Active, old -> archive
    job2 = Job(provider="p", provider_job_id="2", canonical_url="u2", title="T", company="C", status=JobStatus.ACTIVE, first_seen_at=datetime.utcnow() - timedelta(days=8))
    # Applied, old -> keep
    job3 = Job(provider="p", provider_job_id="3", canonical_url="u3", title="T", company="C", status=JobStatus.APPLIED, first_seen_at=datetime.utcnow() - timedelta(days=8))
    
    repo.save(job1)
    repo.save(job2)
    repo.save(job3)
    
    count = repo.archive_expired_jobs()
    assert count == 1
    
    assert repo.get_by_id(job1.id).status == JobStatus.ACTIVE
    assert repo.get_by_id(job2.id).status == JobStatus.ARCHIVED
    assert repo.get_by_id(job3.id).status == JobStatus.APPLIED


def test_repository_exists(repo):
    job = Job(provider="p", provider_job_id="1", canonical_url="u", title="T", company="C")
    repo.save(job)
    
    assert repo.exists(job) is True
    
    new_job = Job(provider="p2", provider_job_id="2", canonical_url="u2", title="T2", company="C2")
    assert repo.exists(new_job) is False


def test_repository_update_evaluation(repo):
    from unittest.mock import MagicMock
    from datetime import datetime
    
    # Setup job
    job = Job(
        provider="p",
        provider_job_id="1",
        canonical_url="https://eval.com/1",
        title="T",
        company="C",
        first_seen_at=datetime(2022, 1, 1),
        last_seen_at=datetime(2022, 1, 2),
        applied_at=datetime(2022, 1, 3),
        archived_at=datetime(2022, 1, 4),
    )
    repo.save(job)
    
    # Setup fake report
    mock_report = MagicMock()
    mock_report.overall_decision = "APPLY"
    mock_report.priority.priority_tier = "P0"
    mock_report.eligibility.model_dump.return_value = {"is_eligible": True}
    mock_report.fit.model_dump.return_value = {"score": 90}
    mock_report.model_dump.return_value = {"full": "report"}
    mock_report.evaluated_at = datetime(2023, 1, 1)
    
    updated_job = repo.update_evaluation("https://eval.com/1", mock_report)
    
    assert updated_job is not None
    assert updated_job.status == JobStatus.ACTIVE
    assert updated_job.overall_decision == "APPLY"
    assert updated_job.priority == "P0"
    assert updated_job.eligibility_result == {"is_eligible": True}
    assert updated_job.fit_result == {"score": 90}
    assert updated_job.evaluation_json == {"full": "report"}
    assert updated_job.evaluated_at == datetime(2023, 1, 1)
    assert updated_job.first_seen_at == datetime(2022, 1, 1)
    assert updated_job.last_seen_at == datetime(2022, 1, 2)
    assert updated_job.applied_at == datetime(2022, 1, 3)
    assert updated_job.archived_at == datetime(2022, 1, 4)
    assert updated_job.canonical_url == "https://eval.com/1"


def test_repository_update_evaluation_not_found(repo):
    from unittest.mock import MagicMock
    from app.repositories.job_repository import RepositoryError
    
    mock_report = MagicMock()
    with pytest.raises(RepositoryError, match="Job not found for canonical URL"):
        repo.update_evaluation("https://missing.com", mock_report)
