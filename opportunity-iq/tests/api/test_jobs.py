"""
Tests for the Job Lifecycle & Retrieval API endpoints.
"""
import pytest
from unittest.mock import MagicMock
from fastapi.testclient import TestClient
import uuid
from datetime import datetime

from app.main import app
from app.api.jobs import get_job_repository
from app.db.models import Job, JobStatus
from app.repositories.job_repository import RepositoryError

client = TestClient(app)

@pytest.fixture
def mock_repo():
    repo = MagicMock()
    app.dependency_overrides[get_job_repository] = lambda: repo
    yield repo
    app.dependency_overrides.clear()


def create_mock_job(status=JobStatus.ACTIVE):
    job = MagicMock(spec=Job)
    job.id = uuid.uuid4()
    job.title = "Software Engineer"
    job.company = "Tech Corp"
    job.location = "Bengaluru"
    job.status = status
    job.priority = "HIGH"
    job.overall_decision = "APPLY"
    job.canonical_url = "http://example.com/job"
    job.application_url = None
    job.salary_min = None
    job.salary_max = None
    job.salary_currency = None
    job.evaluated_at = datetime.utcnow()
    job.applied_at = None
    job.archived_at = None
    
    # Detail fields
    job.eligibility_result = {"is_eligible": True}
    job.fit_result = {"score": 90}
    job.evaluation_json = {"full": "report"}
    return job


def test_list_jobs(mock_repo):
    mock_job = create_mock_job()
    mock_repo.get_jobs_by_filters.return_value = [mock_job]

    response = client.get("/jobs?status=ACTIVE&company=Tech")
    
    assert response.status_code == 200
    data = response.json()
    assert data["page"] == 1
    assert data["limit"] == 20
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["company"] == "Tech Corp"
    mock_repo.get_jobs_by_filters.assert_called_once_with(
        status=JobStatus.ACTIVE,
        priority=None,
        overall_decision=None,
        company="Tech",
        location=None,
        include_archived=False,
        page=1,
        limit=20,
        return_details=True,
    )


def test_list_jobs_pagination_filters_and_search(mock_repo):
    jobs = [create_mock_job() for _ in range(3)]
    jobs[0].title = "Python Engineer"
    jobs[0].company = "Tech Corp"
    jobs[1].title = "Java Engineer"
    jobs[1].company = "Other Corp"
    jobs[2].title = "Go Engineer"
    jobs[2].company = "Tech Corp"
    mock_repo.get_jobs_by_filters.return_value = jobs

    response = client.get("/jobs?status=ACTIVE&company=Tech&search=Engineer&page=2&limit=1")

    assert response.status_code == 200
    data = response.json()
    assert data["page"] == 2
    assert data["limit"] == 1
    assert data["total"] == 2
    assert len(data["items"]) == 1
    assert data["items"][0]["title"] == "Go Engineer"


def test_list_jobs_invalid_status(mock_repo):
    response = client.get("/jobs?status=INVALID")
    assert response.status_code == 400


def test_get_job_success(mock_repo):
    mock_job = create_mock_job()
    mock_repo.get_job.return_value = mock_job
    
    response = client.get(f"/jobs/{mock_job.id}")
    
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(mock_job.id)
    assert data["eligibility_result"] == {"is_eligible": True}
    assert data["evaluation_json"] == {"full": "report"}


def test_get_job_not_found(mock_repo):
    mock_repo.get_job.return_value = None
    response = client.get(f"/jobs/{uuid.uuid4()}")
    assert response.status_code == 404


def test_update_job_status_success(mock_repo):
    mock_job = create_mock_job(JobStatus.ACTIVE)
    mock_job.status = JobStatus.ARCHIVED
    mock_repo.update_status.return_value = mock_job

    response = client.patch(f"/jobs/{mock_job.id}/status", json={"status": "ARCHIVED"})

    assert response.status_code == 200
    assert response.json()["status"] == "ARCHIVED"
    mock_repo.update_status.assert_called_once_with(mock_job.id, JobStatus.ARCHIVED)


def test_update_job_status_invalid_status(mock_repo):
    mock_job = create_mock_job(JobStatus.ACTIVE)
    response = client.patch(f"/jobs/{mock_job.id}/status", json={"status": "PENDING"})

    assert response.status_code == 400


def test_mark_applied(mock_repo):
    mock_job = create_mock_job(JobStatus.APPLIED)
    mock_job.applied_at = datetime.utcnow()
    mock_repo.mark_applied.return_value = mock_job
    
    response = client.patch(f"/jobs/{mock_job.id}/applied")
    
    assert response.status_code == 200
    assert response.json()["status"] == "APPLIED"


def test_update_job_status_missing_job(mock_repo):
    mock_repo.update_status.return_value = None
    response = client.patch(f"/jobs/{uuid.uuid4()}/status", json={"status": "ACTIVE"})

    assert response.status_code == 404


def test_update_job_status_repository_exception_propagation(mock_repo):
    mock_repo.update_status.side_effect = RepositoryError("DB down")
    response = client.patch(f"/jobs/{uuid.uuid4()}/status", json={"status": "ACTIVE"})

    assert response.status_code == 500
    assert response.json()["detail"] == "Database repository failure."


def test_list_jobs_supports_search_and_sorting(mock_repo):
    jobs = [create_mock_job() for _ in range(3)]
    jobs[0].title = "Python Engineer"
    jobs[0].company = "Tech Corp"
    jobs[0].location = "Bengaluru"
    jobs[0].posted_at = datetime(2024, 1, 1)
    jobs[1].title = "Go Engineer"
    jobs[1].company = "Other Corp"
    jobs[1].location = "Delhi"
    jobs[1].posted_at = datetime(2024, 1, 2)
    jobs[2].title = "Java Engineer"
    jobs[2].company = "Tech Corp"
    jobs[2].location = "Mumbai"
    jobs[2].posted_at = datetime(2024, 1, 3)
    mock_repo.get_jobs_by_filters.return_value = {"items": [jobs[2]], "total": 1}

    response = client.get("/jobs?status=ACTIVE&company=Tech&search=Engineer&sort=company&order=asc&page=1&limit=1")

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["title"] == "Java Engineer"


def test_list_jobs_invalid_sort_field(mock_repo):
    response = client.get("/jobs?sort=invalid")
    assert response.status_code == 400


def test_list_jobs_invalid_order(mock_repo):
    response = client.get("/jobs?order=sideways")
    assert response.status_code == 400


def test_archive_job(mock_repo):
    mock_job = create_mock_job(JobStatus.ARCHIVED)
    mock_job.archived_at = datetime.utcnow()
    mock_repo.archive_job.return_value = mock_job
    
    response = client.patch(f"/jobs/{mock_job.id}/archive")
    
    assert response.status_code == 200
    assert response.json()["status"] == "ARCHIVED"


def test_archive_expired_jobs(mock_repo):
    mock_repo.archive_expired_jobs.return_value = 5
    
    response = client.post("/jobs/archive-expired")
    
    assert response.status_code == 200
    assert response.json()["archived_count"] == 5


def test_repository_exception_propagation(mock_repo):
    mock_repo.get_jobs_by_filters.side_effect = RepositoryError("DB down")
    
    response = client.get("/jobs")
    
    assert response.status_code == 500
    assert response.json()["detail"] == "Database repository failure."
