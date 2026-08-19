"""Background scheduler for periodic ingestion runs."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from datetime import datetime, timedelta
from typing import Any, Callable, Literal, Optional, Sequence

from pydantic import BaseModel, Field
from qdrant_client import QdrantClient
from sqlalchemy import select

from app.config import settings
from app.db.models import Job
from app.db.session import get_session
from app.ingestion.base import JobProvider
from app.repositories.job_repository import JobRepository
from app.services.ingestion_pipeline import IngestionPipeline
from app.services.job_indexer import JobIndexerService
from app.services.job_lifecycle import JobLifecycleService
from app.services.job_storage import JobStorageService

logger = logging.getLogger(__name__)


class PipelineRunSummary(BaseModel):
    """Safe, reliable statistics from one scheduler pipeline run."""

    status: Literal["completed", "failed"]
    message: str
    fetched: int = Field(default=0, ge=0)
    normalized: int = Field(default=0, ge=0)
    deduplicated: int = Field(default=0, ge=0)
    inserted: int = Field(default=0, ge=0)
    updated: int = Field(default=0, ge=0)
    evaluated: int = Field(default=0, ge=0)
    deferred: int = Field(default=0, ge=0)
    failed: int = Field(default=0, ge=0)


def create_qdrant_client() -> QdrantClient:
    """Build a Qdrant client from the shared application configuration."""
    if settings.QDRANT_URL:
        return QdrantClient(
            url=settings.QDRANT_URL,
            api_key=settings.QDRANT_API_KEY,
        )
    return QdrantClient(
        host=os.getenv("QDRANT_HOST", "localhost"),
        port=int(os.getenv("QDRANT_PORT", 6333)),
        api_key=settings.QDRANT_API_KEY,
    )


class RecentJobsProvider(JobProvider):
    """Wrap a provider and only expose summaries from the last 24 hours."""

    def __init__(self, provider: JobProvider) -> None:
        self.provider = provider

    async def fetch_jobs(self, *args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        summaries = await self.provider.fetch_jobs(*args, **kwargs)
        cutoff = datetime.utcnow() - timedelta(hours=24)
        filtered: list[dict[str, Any]] = []
        for summary in summaries:
            if self._is_recent(summary, cutoff):
                filtered.append(summary)
        return filtered

    async def fetch_job_details(self, job_summary: dict[str, Any]) -> dict[str, Any]:
        return await self.provider.fetch_job_details(job_summary)

    def _is_recent(self, summary: dict[str, Any], cutoff: datetime) -> bool:
        for field_name in ("posted_at", "posted_date", "posted", "created_at", "date_posted"):
            value = summary.get(field_name)
            if value is None:
                continue
            if isinstance(value, datetime):
                return value >= cutoff
            if isinstance(value, str):
                try:
                    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                except ValueError:
                    continue
                return parsed >= cutoff
        return True


class ScheduledIngestionScheduler:
    """Run ingestion on a fixed set of local wall-clock times."""

    def __init__(
        self,
        *,
        provider_factory: Callable[[], JobProvider],
        ingestion_pipeline: Optional[IngestionPipeline] = None,
        evaluation_pipeline: Optional[Any] = None,
        candidate_factory: Optional[Callable[[], Any]] = None,
        lifecycle_service: Optional[JobLifecycleService] = None,
        vector_store: Optional[Any] = None,
        run_times: Optional[Sequence[str]] = None,
        enabled: bool = True,
        provider_name: str = "generic",
    ) -> None:
        self.provider_factory = provider_factory
        self.ingestion_pipeline = ingestion_pipeline
        self.evaluation_pipeline = evaluation_pipeline
        self.candidate_factory = candidate_factory
        self.lifecycle_service = lifecycle_service
        self.vector_store = vector_store
        self.run_times = self._normalize_run_times(run_times or ["08:00", "20:00"])
        self.enabled = enabled
        self.provider_name = provider_name
        self._task: Optional[asyncio.Task[None]] = None
        self._active = False
        self.is_running = False
        self.last_run_summary: PipelineRunSummary | None = None

    @property
    def is_active(self) -> bool:
        """Return whether a one-shot pipeline run is currently active."""
        return self._active

    def _normalize_run_times(self, run_times: Sequence[str]) -> list[str]:
        normalized: list[str] = []
        for value in run_times:
            if value is None:
                continue
            text = str(value).strip()
            if not text:
                continue
            if len(text) == 5 and text[2] == ":":
                hours, minutes = text.split(":", 1)
                if hours.isdigit() and minutes.isdigit():
                    normalized.append(f"{int(hours):02d}:{int(minutes):02d}")
                    continue
            normalized.append(text)
        return sorted(dict.fromkeys(normalized))

    def _create_job_indexer(self) -> JobIndexerService:
        """Build the runtime Qdrant job indexer using existing shared dependencies."""
        return JobIndexerService(
            vector_store=(
                self.vector_store
                if self.vector_store is not None
                else create_qdrant_client()
            ),
            embedding_pipeline=None,
            chunker=None,
        )

    def _seconds_until_next_run(self) -> int:
        if not self.run_times:
            return 60

        current_time = datetime.now()
        current_minutes = current_time.hour * 60 + current_time.minute
        next_times = []
        for run_time in self.run_times:
            hours, minutes = map(int, run_time.split(":", 1))
            run_minutes = hours * 60 + minutes
            if run_minutes > current_minutes:
                next_times.append(run_minutes - current_minutes)
            elif run_minutes == current_minutes:
                next_times.append(0)

        if not next_times:
            next_run = 24 * 60 - current_minutes + (int(self.run_times[0].split(":", 1)[0]) * 60 + int(self.run_times[0].split(":", 1)[1]))
            return max(next_run * 60, 60)

        return min(next_times) * 60

    async def start(self) -> None:
        """Start the scheduler loop if it is not already running."""
        if not self.enabled:
            logger.info("recurring scheduler disabled")
            return
        if self.is_running:
            return

        logger.info("scheduler started")
        self.is_running = True
        self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        """Stop the scheduler loop and wait for it to exit."""
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

        self.is_running = False
        logger.info("scheduler stopped")

    async def _run_loop(self) -> None:
        try:
            while True:
                delay = self._seconds_until_next_run()
                await asyncio.sleep(delay)
                if self.enabled:
                    await self.run_once()
        except asyncio.CancelledError:
            return
        except Exception as exc:  # pragma: no cover - defensive logging
            logger.error("scheduler failed: %s", exc)
            await asyncio.sleep(60)

    async def run_once(self) -> bool:
        """Run one complete pipeline pass when no other pass is active."""
        if self._active:
            logger.info("skipped because another run is active")
            return False

        self._active = True
        start_time = time.monotonic()
        logger.info("ingestion started")

        try:
            provider = RecentJobsProvider(self.provider_factory())

            if self.ingestion_pipeline is None:
                with get_session() as session:
                    repository = JobRepository(session)
                    storage_service = JobStorageService(
                        repository,
                        indexer=self._create_job_indexer(),
                    )
                    pipeline = IngestionPipeline(provider=provider, storage_service=storage_service)
                    result = await pipeline.run(provider_name=self.provider_name)
            else:
                result = await self.ingestion_pipeline.run(provider_name=self.provider_name)

            logger.info("jobs fetched")
            if getattr(result, "jobs_inserted", 0):
                logger.info("jobs inserted")
            if getattr(result, "jobs_updated", 0):
                logger.info("jobs updated")

            evaluated_count = 0
            deferred_count = 0
            evaluation_failed_count = 0
            if self.evaluation_pipeline is not None and self.candidate_factory is not None:
                # Load candidate once, run evaluation for each persisted job returned by ingestion
                candidate = self.candidate_factory()
                if candidate is None:
                    logger.info("no candidate available; skipping evaluation")
                else:
                    with get_session() as session:
                        repository = JobRepository(session)
                        # Expect the ingestion pipeline to have provided canonical URLs of persisted jobs
                        persisted = getattr(result, "persisted_jobs", []) or []
                        evaluation_batch = persisted[: settings.MAX_EVALUATIONS_PER_RUN]
                        deferred_count = len(persisted) - len(evaluation_batch)
                        if deferred_count:
                            logger.info(
                                "evaluation deferred for %s jobs due to per-run cap",
                                deferred_count,
                            )
                        for index, canonical_url in enumerate(evaluation_batch):
                            try:
                                persisted_job = repository.find_by_canonical_url(canonical_url)
                                if persisted_job is None:
                                    logger.warning(f"persisted job not found for canonical_url: {canonical_url}")
                                    continue
                                job_posting = repository.to_job_posting(persisted_job)
                                evaluate_job = getattr(self.evaluation_pipeline, "evaluate_job", None)
                                if callable(evaluate_job):
                                    evaluate_job(
                                        candidate,
                                        job_posting,
                                        persisted_job_id=persisted_job.id,
                                    )
                                    evaluated_count += 1
                            except Exception as exc:
                                evaluation_failed_count += 1
                                logger.error(f"failed to evaluate job {canonical_url}: {exc}")
                            if (
                                index < len(evaluation_batch) - 1
                                and settings.EVALUATION_DELAY_SECONDS > 0
                            ):
                                await asyncio.sleep(settings.EVALUATION_DELAY_SECONDS)
                logger.info("jobs evaluated")
            else:
                logger.info("jobs evaluated")

            if self.lifecycle_service is not None:
                await self.lifecycle_service.run_lifecycle()

            logger.info("ingestion completed")

            duration_ms = int((time.monotonic() - start_time) * 1000)
            logger.info("run duration: %sms", duration_ms)
            self.last_run_summary = PipelineRunSummary(
                status="completed",
                message="Pipeline completed.",
                fetched=getattr(result, "jobs_fetched", 0),
                normalized=getattr(result, "jobs_normalized", 0),
                deduplicated=getattr(result, "jobs_deduplicated", 0),
                inserted=getattr(result, "jobs_inserted", 0),
                updated=getattr(result, "jobs_updated", 0),
                evaluated=evaluated_count,
                deferred=deferred_count,
                failed=getattr(result, "jobs_failed", 0) + evaluation_failed_count,
            )
            return True
        except Exception as exc:  # pragma: no cover - defensive logging
            logger.error("scheduler run failed: %s", exc)
            self.last_run_summary = PipelineRunSummary(
                status="failed",
                message="Pipeline run failed.",
            )
            return False
        finally:
            self._active = False
