"""
Tests for JobStorageService.
"""
from datetime import datetime, timezone
import pytest
from unittest.mock import MagicMock

from app.db.models import Job, JobStatus
from app.models.job import JobPosting
from app.repositories.job_repository import JobRepository
from app.services.job_storage import JobStorageService


@pytest.fixture
def mock_repo():
    return MagicMock(spec=JobRepository)


@pytest.fixture
def service(mock_repo):
    return JobStorageService(repository=mock_repo)


@pytest.fixture
def sample_job_posting():
    return JobPosting(
        job_id="test_id_123",
        title="Data Scientist",
        company_name="AI Labs",
        location="Remote",
        raw_description="A job description.",
        clean_description="A cleaned job description.",
        key_responsibilities=["Build reliable data products."],
        requirements=[{
            "category": "Language",
            "description": "Python",
            "is_mandatory": True,
            "min_years_experience": 3,
        }],
        required_skills=["Python"],
        preferred_skills=["SQL"],
        required_education="Bachelor's degree",
        source_info={
            "platform": "naukri",
            "external_job_id": "test_id_123",
            "original_url": "https://naukri.com/test_id_123",
        },
        posted_date=datetime.now(timezone.utc).date()
    )


def test_store_job_new(service, mock_repo, sample_job_posting):
    # Setup mock to return None (not found)
    mock_repo.find_by_canonical_url.return_value = None
    mock_repo.find_by_provider_id.return_value = None
    
    result = service.store_job(sample_job_posting)
    
    assert result == "NEW"
    mock_repo.save.assert_called_once()
    mock_repo.update.assert_not_called()
    
    saved_job = mock_repo.save.call_args[0][0]
    assert saved_job.provider == "naukri"
    assert saved_job.provider_job_id == "test_id_123"
    assert saved_job.canonical_url == "https://naukri.com/test_id_123"
    assert saved_job.status == JobStatus.NEW
    assert saved_job.first_seen_at is not None
    assert saved_job.last_seen_at is not None
    assert saved_job.normalized_payload == sample_job_posting.model_dump(mode="json")


def test_store_job_existing(service, mock_repo, sample_job_posting):
    # Setup existing job in DB
    existing_job = Job(
        id="some-uuid",
        provider="naukri",
        provider_job_id="test_id_123",
        canonical_url="https://naukri.com/test_id_123",
        title="Old Title",
        company="AI Labs",
        status=JobStatus.ACTIVE,
        first_seen_at=datetime(2023, 1, 1),
        last_seen_at=datetime(2023, 1, 1),
        priority="P1",
        evaluation_json={"some": "data"}
    )
    
    mock_repo.find_by_canonical_url.return_value = existing_job
    
    # Store it again
    result = service.store_job(sample_job_posting)
    
    assert result == "EXISTING"
    mock_repo.update.assert_called_once_with(existing_job)
    mock_repo.save.assert_not_called()
    
    # Check what was updated
    assert existing_job.title == "Data Scientist" # Updated
    assert existing_job.last_seen_at > datetime(2023, 1, 1) # Updated
    
    # Check what was preserved
    assert existing_job.first_seen_at == datetime(2023, 1, 1)
    assert existing_job.status == JobStatus.ACTIVE
    assert existing_job.priority == "P1"
    assert existing_job.evaluation_json == {"some": "data"}
    assert existing_job.normalized_payload == sample_job_posting.model_dump(mode="json")
