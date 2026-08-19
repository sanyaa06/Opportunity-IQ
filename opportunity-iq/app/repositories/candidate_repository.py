"""Repository for managing CandidateProfile persistence."""
import logging
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models import Candidate
from app.models.candidate import CandidateProfile

logger = logging.getLogger(__name__)


class DatabaseError(Exception):
    """Base exception for database errors."""
    pass


class RepositoryError(DatabaseError):
    """Exception raised for repository operation failures."""
    pass


class CandidateRepository:
    """Repository handling persistence for candidate profiles."""

    def __init__(self, session: Session):
        self.session = session

    def get_by_id(self, candidate_id: str) -> Optional[Candidate]:
        """Fetch a candidate by its immutable candidate_id."""
        try:
            stmt = select(Candidate).where(Candidate.candidate_id == candidate_id)
            return self.session.execute(stmt).scalar_one_or_none()
        except SQLAlchemyError as exc:
            raise RepositoryError(f"Failed to get candidate by id: {exc}") from exc

    def get_latest(self) -> Optional[Candidate]:
        """Fetch the most recently updated candidate profile."""
        try:
            stmt = select(Candidate).order_by(Candidate.updated_at.desc()).limit(1)
            return self.session.execute(stmt).scalar_one_or_none()
        except SQLAlchemyError as exc:
            raise RepositoryError(f"Failed to get latest candidate: {exc}") from exc

    def to_candidate_profile(self, candidate: Candidate) -> CandidateProfile:
        """Reconstruct a validated domain profile from a persisted candidate."""
        return CandidateProfile.model_validate(candidate.profile_json)

    def save(self, candidate: CandidateProfile) -> Candidate:
        """Persist a validated candidate profile, inserting or updating as needed."""
        logger.info("candidate persistence started")
        try:
            existing = self.get_by_id(candidate.candidate_id)
            if existing:
                existing.profile_json = candidate.model_dump(mode="json")
                existing.updated_at = datetime.utcnow()
                self.session.commit()
                self.session.refresh(existing)
                logger.info("candidate updated")
                return existing

            candidate_record = Candidate(
                candidate_id=candidate.candidate_id,
                profile_json=candidate.model_dump(mode="json"),
            )
            self.session.add(candidate_record)
            self.session.commit()
            self.session.refresh(candidate_record)
            logger.info("candidate created")
            return candidate_record
        except SQLAlchemyError as exc:
            self.session.rollback()
            raise RepositoryError(f"Failed to persist candidate profile: {exc}") from exc
        finally:
            logger.info("candidate persistence completed")
