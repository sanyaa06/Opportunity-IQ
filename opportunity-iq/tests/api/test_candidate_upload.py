"""Tests for resume upload candidate persistence."""
from io import BytesIO
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import Candidate
from app.main import app
from app.models.candidate import CandidateProfile
from app.repositories.candidate_repository import RepositoryError
from app.db.session import get_session

client = TestClient(app)


def make_candidate(candidate_id: str, full_name: str) -> CandidateProfile:
    return CandidateProfile(
        candidate_id=candidate_id,
        personal_info={
            "full_name": full_name,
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


def test_resume_upload_persists_candidate():
    profile = make_candidate("cand-upload-1", "Jane Doe")

    with patch("app.main.process_resume", return_value=profile):
        response = client.post(
            "/candidate/upload-resume",
            files={"resume": ("resume.pdf", BytesIO(b"%PDF-1.4 dummy"), "application/pdf")},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["candidate"]["candidate_id"] == "cand-upload-1"
    assert data["candidate"]["personal_info"]["full_name"] == "Jane Doe"

    with get_session() as session:
        candidate = session.execute(
            select(Candidate).where(Candidate.candidate_id == "cand-upload-1")
        ).scalar_one_or_none()
        assert candidate is not None
        assert candidate.profile_json["personal_info"]["full_name"] == "Jane Doe"


def test_resume_upload_updates_existing_candidate():
    initial = make_candidate("cand-upload-2", "Jane Doe")
    updated = make_candidate("cand-upload-2", "Jane Smith")

    with patch("app.main.process_resume", return_value=initial):
        response1 = client.post(
            "/candidate/upload-resume",
            files={"resume": ("resume.pdf", BytesIO(b"%PDF-1.4 dummy"), "application/pdf")},
        )
    assert response1.status_code == 200

    with patch("app.main.process_resume", return_value=updated):
        response2 = client.post(
            "/candidate/upload-resume",
            files={"resume": ("resume.pdf", BytesIO(b"%PDF-1.4 dummy"), "application/pdf")},
        )
    assert response2.status_code == 200
    assert response2.json()["candidate"]["personal_info"]["full_name"] == "Jane Smith"

    with get_session() as session:
        candidate = session.execute(
            select(Candidate).where(Candidate.candidate_id == "cand-upload-2")
        ).scalar_one_or_none()
        assert candidate is not None
        assert candidate.profile_json["personal_info"]["full_name"] == "Jane Smith"


def test_resume_upload_response_unchanged_on_persistence():
    profile = make_candidate("cand-upload-3", "Jane Doe")

    with patch("app.main.process_resume", return_value=profile):
        response = client.post(
            "/candidate/upload-resume",
            files={"resume": ("resume.pdf", BytesIO(b"%PDF-1.4 dummy"), "application/pdf")},
        )

    assert response.status_code == 200
    assert response.json()["status"] == "success"
    assert "candidate" in response.json()


def test_resume_upload_propagates_persistence_failure():
    profile = make_candidate("cand-upload-4", "Jane Doe")

    with patch("app.main.process_resume", return_value=profile), patch(
        "app.repositories.candidate_repository.CandidateRepository.save",
        side_effect=RepositoryError("DB down"),
    ):
        response = client.post(
            "/candidate/upload-resume",
            files={"resume": ("resume.pdf", BytesIO(b"%PDF-1.4 dummy"), "application/pdf")},
        )

    assert response.status_code == 500
    assert response.json()["message"] == "An unexpected internal error occurred."
