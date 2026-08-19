import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.job import IngestionResult
from app.services.scheduler import ScheduledIngestionScheduler


class DummyIngestionPipeline:
    def __init__(self):
        self.calls = 0

    async def run(self, **kwargs):
        self.calls += 1
        return IngestionResult(jobs_fetched=1, jobs_inserted=1, jobs_updated=0)


class BlockingIngestionPipeline(DummyIngestionPipeline):
    async def run(self, **kwargs):
        self.calls += 1
        await asyncio.sleep(0.05)
        return IngestionResult(jobs_fetched=1, jobs_inserted=1, jobs_updated=0)


class DummyLifecycleService:
    def __init__(self):
        self.calls = 0

    async def run_lifecycle(self):
        self.calls += 1
        return 1


@pytest.mark.asyncio
async def test_scheduler_starts_correctly():
    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        ingestion_pipeline=DummyIngestionPipeline(),
        run_times=["00:00"],
        enabled=True,
    )

    await scheduler.start()
    assert scheduler.is_running is True

    await scheduler.stop()
    assert scheduler.is_running is False


@pytest.mark.asyncio
async def test_scheduler_triggers_ingestion_once_per_run():
    ingestion_pipeline = DummyIngestionPipeline()
    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        ingestion_pipeline=ingestion_pipeline,
        run_times=["00:00"],
        enabled=True,
    )

    ran = await scheduler.run_once()

    assert ran is True
    assert ingestion_pipeline.calls == 1


@pytest.mark.asyncio
async def test_overlapping_runs_are_skipped():
    ingestion_pipeline = BlockingIngestionPipeline()
    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        ingestion_pipeline=ingestion_pipeline,
        run_times=["00:00"],
        enabled=True,
    )

    first_run = asyncio.create_task(scheduler.run_once())
    second_run = asyncio.create_task(scheduler.run_once())
    results = await asyncio.gather(first_run, second_run)

    assert results.count(True) == 1
    assert ingestion_pipeline.calls == 1


@pytest.mark.asyncio
async def test_scheduler_runs_lifecycle_after_ingestion():
    ingestion_pipeline = DummyIngestionPipeline()
    lifecycle_service = DummyLifecycleService()
    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        ingestion_pipeline=ingestion_pipeline,
        lifecycle_service=lifecycle_service,
        run_times=["00:00"],
        enabled=True,
    )

    ran = await scheduler.run_once()

    assert ran is True
    assert ingestion_pipeline.calls == 1
    assert lifecycle_service.calls == 1


@pytest.mark.asyncio
async def test_scheduler_disabled_recurring_config_still_allows_manual_run():
    ingestion_pipeline = DummyIngestionPipeline()
    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        ingestion_pipeline=ingestion_pipeline,
        run_times=["00:00"],
        enabled=False,
    )

    ran = await scheduler.run_once()

    assert ran is True
    assert ingestion_pipeline.calls == 1


@pytest.mark.asyncio
async def test_disabled_scheduler_does_not_start_recurring_loop():
    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        ingestion_pipeline=DummyIngestionPipeline(),
        enabled=False,
    )

    await scheduler.start()

    assert scheduler.is_running is False
    assert scheduler._task is None


@pytest.mark.asyncio
async def test_scheduler_exposes_reliable_run_summary():
    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        ingestion_pipeline=DummyIngestionPipeline(),
        enabled=False,
    )

    assert await scheduler.run_once() is True

    assert scheduler.last_run_summary is not None
    assert scheduler.last_run_summary.status == "completed"
    assert scheduler.last_run_summary.fetched == 1
    assert scheduler.last_run_summary.inserted == 1
    assert scheduler.last_run_summary.evaluated == 0


@pytest.mark.asyncio
async def test_scheduler_resets_active_state_after_failure():
    pipeline = MagicMock()
    pipeline.run = AsyncMock(side_effect=RuntimeError("secret internal failure"))
    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        ingestion_pipeline=pipeline,
        enabled=False,
    )

    assert await scheduler.run_once() is False
    assert scheduler.is_active is False
    assert scheduler.last_run_summary is not None
    assert scheduler.last_run_summary.status == "failed"
    assert scheduler.last_run_summary.message == "Pipeline run failed."
