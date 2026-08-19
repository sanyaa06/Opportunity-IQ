"""Dashboard API routes for job statistics."""

import logging
from typing import Generator

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.repositories.job_repository import JobRepository, RepositoryError
from app.schemas.dashboard import DashboardStatsResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/dashboard", tags=["Dashboard API"])


def get_db() -> Generator[Session, None, None]:
    """Dependency that provides a database session for each request."""
    with get_session() as session:
        yield session


def get_dashboard_repository(db: Session = Depends(get_db)) -> JobRepository:
    """Dependency injection for the dashboard repository."""
    return JobRepository(db)


@router.get("", response_model=DashboardStatsResponse)
def get_dashboard_stats(repo: JobRepository = Depends(get_dashboard_repository)):
    """Return aggregated dashboard statistics for the frontend."""
    try:
        stats = repo.get_dashboard_stats()
        logger.info("dashboard statistics fetched")
        return DashboardStatsResponse(**stats)
    except RepositoryError as exc:
        logger.error("Failed to fetch dashboard statistics: %s", exc)
        raise HTTPException(status_code=500, detail="Database repository failure.") from exc
