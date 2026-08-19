"""Tests for the dashboard statistics API."""

import pytest
from unittest.mock import MagicMock
from fastapi.testclient import TestClient

from app.api.dashboard import get_dashboard_repository
from app.main import app
from app.repositories.job_repository import RepositoryError

client = TestClient(app)


@pytest.fixture
def mock_repo():
    repo = MagicMock()
    app.dependency_overrides[get_dashboard_repository] = lambda: repo
    yield repo
    app.dependency_overrides.clear()


def test_dashboard_statistics_computed_correctly(mock_repo):
    mock_repo.get_dashboard_stats.return_value = {
        "total_jobs": 4,
        "new_jobs": 1,
        "active_jobs": 2,
        "applied_jobs": 1,
        "archived_jobs": 0,
        "high_priority": 2,
        "medium_priority": 1,
        "low_priority": 1,
        "apply_count": 2,
        "consider_count": 1,
        "pass_count": 1,
        "jobs_today": 3,
        "jobs_this_week": 4,
    }

    response = client.get("/dashboard")

    assert response.status_code == 200
    assert response.json() == {
        "total_jobs": 4,
        "new_jobs": 1,
        "active_jobs": 2,
        "applied_jobs": 1,
        "archived_jobs": 0,
        "high_priority": 2,
        "medium_priority": 1,
        "low_priority": 1,
        "apply_count": 2,
        "consider_count": 1,
        "pass_count": 1,
        "jobs_today": 3,
        "jobs_this_week": 4,
    }


def test_dashboard_statistics_empty_database(mock_repo):
    mock_repo.get_dashboard_stats.return_value = {
        "total_jobs": 0,
        "new_jobs": 0,
        "active_jobs": 0,
        "applied_jobs": 0,
        "archived_jobs": 0,
        "high_priority": 0,
        "medium_priority": 0,
        "low_priority": 0,
        "apply_count": 0,
        "consider_count": 0,
        "pass_count": 0,
        "jobs_today": 0,
        "jobs_this_week": 0,
    }

    response = client.get("/dashboard")

    assert response.status_code == 200
    assert response.json()["total_jobs"] == 0
    assert response.json()["new_jobs"] == 0


def test_dashboard_statistics_repository_exception_propagation(mock_repo):
    mock_repo.get_dashboard_stats.side_effect = RepositoryError("DB down")

    response = client.get("/dashboard")

    assert response.status_code == 500
    assert response.json()["detail"] == "Database repository failure."
