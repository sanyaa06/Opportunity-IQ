"""Tests for the current persisted candidate endpoint."""

import contextlib
from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import Base
from app.db.models import Candidate
from app.main import app
from app.models.candidate import CandidateProfile


client = TestClient(app)


def _profile(candidate_id: str, name: str) -> CandidateProfile:
    return CandidateProfile(
        candidate_id=candidate_id,
        personal_info={
            "full_name": name,
            "email": f"{candidate_id}@example.com",
            "location": "Bengaluru",
        },
        education=[
            {
                "institution": "Example University",
                "degree": "B.Tech",
                "field_of_study": "Computer Science",
            }
        ],
        experience=[],
        projects=[],
        skills=[{"name": "Python"}],
        certifications=[],
        preferred_roles=["Software Engineer"],
        preferred_locations=["Bengaluru"],
    )


def _session_context(records: list[Candidate]):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    session.add_all(records)
    session.commit()

    @contextlib.contextmanager
    def fake_session():
        yield session

    return fake_session, session


def test_current_candidate_returns_validated_profile(monkeypatch):
    updated_at = datetime.utcnow()
    profile = _profile("candidate-current", "Current Candidate")
    record = Candidate(
        candidate_id=profile.candidate_id,
        profile_json=profile.model_dump(mode="json"),
        updated_at=updated_at,
    )
    fake_session, session = _session_context([record])
    monkeypatch.setattr("app.main.get_session", fake_session)

    try:
        response = client.get("/candidate/current")
    finally:
        session.close()

    assert response.status_code == 200
    payload = response.json()
    validated = CandidateProfile.model_validate(payload["candidate"])
    assert validated.candidate_id == "candidate-current"
    assert validated.skills[0].name == "Python"
    assert payload["last_updated"] == updated_at.isoformat()


def test_current_candidate_returns_404_when_none_exists(monkeypatch):
    fake_session, session = _session_context([])
    monkeypatch.setattr("app.main.get_session", fake_session)

    try:
        response = client.get("/candidate/current")
    finally:
        session.close()

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "No candidate profile is currently used for matching."
    )


def test_current_candidate_selects_latest_updated_profile(monkeypatch):
    now = datetime.utcnow()
    older_profile = _profile("candidate-older", "Older Candidate")
    latest_profile = _profile("candidate-latest", "Latest Candidate")
    fake_session, session = _session_context(
        [
            Candidate(
                candidate_id=older_profile.candidate_id,
                profile_json=older_profile.model_dump(mode="json"),
                updated_at=now - timedelta(days=1),
            ),
            Candidate(
                candidate_id=latest_profile.candidate_id,
                profile_json=latest_profile.model_dump(mode="json"),
                updated_at=now,
            ),
        ]
    )
    monkeypatch.setattr("app.main.get_session", fake_session)

    try:
        response = client.get("/candidate/current")
    finally:
        session.close()

    assert response.status_code == 200
    assert response.json()["candidate"]["candidate_id"] == "candidate-latest"
