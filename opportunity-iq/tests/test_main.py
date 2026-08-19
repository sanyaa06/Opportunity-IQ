"""
Tests for FastAPI main application endpoints.
"""

import contextlib
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.db.models import Candidate
from app.models.candidate import CandidateProfile
from app.repositories.candidate_repository import CandidateRepository
from app.main import app, _build_candidate_factory, _create_evaluation_pipeline

client = TestClient(app)


def test_health_check():
    """Test health check endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"
    assert "app_name" in data


def test_root():
    """Test root endpoint."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "message" in data


def test_build_candidate_factory_returns_persisted_candidate_profile():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    candidate_record = CandidateProfile(
        candidate_id="cand-test",
        personal_info={
            "full_name": "Test User",
            "email": "test@example.com",
            "location": "Boston, MA",
        },
        education=[],
        experience=[],
        projects=[],
        skills=[],
        certifications=[],
        preferred_roles=[],
        preferred_locations=[],
    )
    CandidateRepository(session).save(candidate_record)

    @contextlib.contextmanager
    def fake_session():
        yield session

    with patch("app.main.get_session", fake_session):
        candidate_factory = _build_candidate_factory()
        loaded_candidate = candidate_factory()

    assert loaded_candidate is not None
    assert isinstance(loaded_candidate, CandidateProfile)
    assert loaded_candidate.candidate_id == "cand-test"
    assert loaded_candidate.personal_info.full_name == "Test User"


@pytest.mark.asyncio
async def test_startup_event_wires_scheduler_with_evaluation_pipeline_and_candidate_factory(monkeypatch):
    scheduler_mock = MagicMock()
    scheduler_mock.start = AsyncMock()

    monkeypatch.setattr("app.main.settings.SCHEDULER_ENABLED", True)
    monkeypatch.setattr("app.main.settings.SCHEDULER_RUN_TIMES", "07:00,19:00")

    with patch("app.main.ScheduledIngestionScheduler", return_value=scheduler_mock) as scheduler_cls, patch(
        "app.main._create_evaluation_pipeline", return_value=object()
    ) as pipeline_factory, patch("app.main._build_candidate_factory", return_value=lambda: None) as factory_builder:
        await app.router.startup() if False else None
        # Call startup_event directly to avoid lifecycle complexity
        from app.main import startup_event

        await startup_event()

    scheduler_cls.assert_called_once()
    _, kwargs = scheduler_cls.call_args
    assert kwargs["run_times"] == ["07:00", "19:00"]
    assert "evaluation_pipeline" in kwargs
    assert "candidate_factory" in kwargs
    assert kwargs["evaluation_pipeline"] == pipeline_factory.return_value
    assert callable(kwargs["candidate_factory"])
    assert kwargs["enabled"] is True
    assert kwargs["provider_name"] == "naukri"
    scheduler_mock.start.assert_awaited_once()


@pytest.mark.asyncio
async def test_startup_constructs_shared_scheduler_without_starting_recurring_loop(monkeypatch):
    scheduler_mock = MagicMock()
    scheduler_mock.start = AsyncMock()
    monkeypatch.setattr("app.main.settings.SCHEDULER_ENABLED", False)

    with patch("app.main.ScheduledIngestionScheduler", return_value=scheduler_mock) as scheduler_cls, patch(
        "app.main._create_evaluation_pipeline", return_value=object()
    ), patch("app.main._build_candidate_factory", return_value=lambda: None):
        from app.main import startup_event

        await startup_event()

    scheduler_cls.assert_called_once()
    assert scheduler_cls.call_args.kwargs["enabled"] is False
    assert app.state.scheduler is scheduler_mock
    scheduler_mock.start.assert_not_awaited()
