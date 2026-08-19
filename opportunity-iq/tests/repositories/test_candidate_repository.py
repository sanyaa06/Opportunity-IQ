"""Tests for the CandidateRepository."""
import pytest
from datetime import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.db.models import Candidate
from app.models.candidate import CandidateProfile
from app.repositories.candidate_repository import CandidateRepository, RepositoryError


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def repo(db_session):
    return CandidateRepository(session=db_session)


def make_candidate(candidate_id: str) -> CandidateProfile:
    return CandidateProfile(
        candidate_id=candidate_id,
        personal_info={
            "full_name": "Jane Doe",
            "email": "jane@example.com",
            "location": "San Francisco, CA",
        },
        education=[],
        experience=[],
        projects=[],
        skills=[],
        certifications=[],
        preferred_roles=[],
        preferred_locations=[],
    )


def test_candidate_repository_create(repo):
    profile = make_candidate("cand-1")
    saved = repo.save(profile)

    assert saved.id is not None
    assert saved.candidate_id == "cand-1"
    assert saved.profile_json["personal_info"]["full_name"] == "Jane Doe"
    assert saved.created_at is not None
    assert saved.updated_at is not None
    assert saved.updated_at >= saved.created_at


def test_candidate_repository_update(repo):
    profile = make_candidate("cand-2")
    saved = repo.save(profile)

    profile.personal_info.full_name = "Jane Smith"
    updated = repo.save(profile)

    assert updated.id == saved.id
    assert updated.profile_json["personal_info"]["full_name"] == "Jane Smith"
    assert updated.updated_at >= saved.updated_at


def test_candidate_repository_get_by_id(repo):
    profile = make_candidate("cand-3")
    repo.save(profile)

    found = repo.get_by_id("cand-3")
    assert found is not None
    assert found.candidate_id == "cand-3"


def test_candidate_repository_get_latest(repo):
    profile1 = make_candidate("cand-4")
    profile2 = make_candidate("cand-5")
    repo.save(profile1)
    repo.save(profile2)

    latest = repo.get_latest()
    assert latest is not None
    assert latest.candidate_id == "cand-5"
