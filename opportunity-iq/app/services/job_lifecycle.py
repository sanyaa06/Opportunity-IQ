"""Lifecycle orchestration for persisted job records."""

from __future__ import annotations

import logging
from typing import Optional

from app.repositories.job_repository import JobRepository

logger = logging.getLogger(__name__)


class JobLifecycleService:
    """Coordinate post-ingestion lifecycle cleanup for jobs."""

    def __init__(self, repository: JobRepository) -> None:
        self.repository = repository

    async def run_lifecycle(self) -> int:
        """Archive expired active jobs and return the number archived."""
        logger.info("lifecycle started")
        archived_count = self.repository.archive_expired_jobs()
        logger.info("jobs archived: %s", archived_count)
        logger.info("lifecycle completed")
        return archived_count
