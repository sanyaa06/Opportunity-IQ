import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.config import settings
from app.db.models import Job, JobStatus
from app.db.session import get_session
from app.models.job import IngestionResult
from app.models.job import JobPosting
from app.main import _create_evaluation_pipeline
from app.repositories.job_repository import JobRepository
from app.services.scheduler import ScheduledIngestionScheduler


@pytest.fixture(autouse=True)
def _disable_scheduler_evaluation_delay(monkeypatch):
    monkeypatch.setattr(settings, "MAX_EVALUATIONS_PER_RUN", 5)
    monkeypatch.setattr(settings, "EVALUATION_DELAY_SECONDS", 0)


class DummyIngestionPipelineWithPersisted:
    def __init__(self, persisted_jobs=None):
        self.persisted_jobs = persisted_jobs or ["https://example/1", "https://example/2"]

    async def run(self, **kwargs):
        # Return two persisted canonical URLs
        return IngestionResult(jobs_fetched=2, jobs_inserted=2, persisted_jobs=self.persisted_jobs)


def _normalized_payload(job_id: str, canonical_url: str) -> dict:
    return JobPosting(
        job_id=job_id,
        title="Data Engineer",
        company_name="Data Co",
        location="Remote",
        raw_description="Build data pipelines with Python.",
        requirements=[{"description": "Python", "category": "Language"}],
        source_info={
            "platform": "naukri",
            "external_job_id": job_id,
            "original_url": canonical_url,
        },
    ).model_dump(mode="json")


def test_scheduler_and_evaluation_share_configured_qdrant_client():
    qdrant_client = MagicMock()
    evaluation_pipeline = _create_evaluation_pipeline(vector_store=qdrant_client)
    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        evaluation_pipeline=evaluation_pipeline,
        vector_store=qdrant_client,
    )

    assert evaluation_pipeline.job_retriever is not None
    assert evaluation_pipeline.job_retriever.vector_store is qdrant_client
    assert scheduler._create_job_indexer().vector_store is qdrant_client


@pytest.mark.asyncio
async def test_scheduler_evaluates_once_per_persisted_job():
    # Prepare DB records for the persisted URLs
    import uuid
    with get_session() as session:
        url1 = f"https://example/{uuid.uuid4().hex}"
        url2 = f"https://example/{uuid.uuid4().hex}"
        job1 = Job(provider="p", provider_job_id="1", canonical_url=url1, title="T1", company="C", status=JobStatus.NEW, normalized_payload=_normalized_payload("provider-1", url1))
        job2 = Job(provider="p", provider_job_id="2", canonical_url=url2, title="T2", company="C", status=JobStatus.NEW, normalized_payload=_normalized_payload("provider-2", url2))
        session.add_all([job1, job2])
        session.commit()
        persisted_ids = {job1.id, job2.id}

    # Track evaluation invocations
    eval_pipeline = MagicMock()
    eval_pipeline.evaluate_job = MagicMock()

    # Candidate factory returns a simple candidate object
    candidate_obj = SimpleNamespace(candidate_id="cand-1")
    candidate_factory = lambda: candidate_obj

    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        ingestion_pipeline=DummyIngestionPipelineWithPersisted([url1, url2]),
        evaluation_pipeline=eval_pipeline,
        candidate_factory=candidate_factory,
        run_times=["00:00"],
        enabled=True,
    )

    ran = await scheduler.run_once()

    assert ran is True
    # evaluate_job should be called exactly twice (once per persisted job)
    assert eval_pipeline.evaluate_job.call_count == 2
    evaluated_jobs = [call.args[1] for call in eval_pipeline.evaluate_job.call_args_list]
    assert all(isinstance(job, JobPosting) for job in evaluated_jobs)
    assert {job.job_id for job in evaluated_jobs} == {"provider-1", "provider-2"}
    assert {
        call.kwargs["persisted_job_id"]
        for call in eval_pipeline.evaluate_job.call_args_list
    } == persisted_ids


@pytest.mark.asyncio
async def test_scheduler_uses_repository_to_job_posting_before_evaluation():
    import uuid
    with get_session() as session:
        url = f"https://example/{uuid.uuid4().hex}"
        payload = JobPosting(
            job_id="provider-1",
            title="Senior Python Engineer",
            company_name="Example Co",
            location="Remote",
            raw_description="Build backend services in Python.",
            requirements=[{"description": "Python", "category": "Language"}],
            source_info={
                "platform": "naukri",
                "external_job_id": "provider-1",
                "original_url": url,
            },
        ).model_dump(mode="json")
        job = Job(provider="p", provider_job_id="1", canonical_url=url, title="T1", company="C", status=JobStatus.NEW, normalized_payload=payload)
        session.add(job)
        session.commit()
        persisted_job_id = job.id

    eval_pipeline = MagicMock()
    eval_pipeline.evaluate_job = MagicMock()
    candidate_obj = SimpleNamespace(candidate_id="cand-1")

    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        ingestion_pipeline=DummyIngestionPipelineWithPersisted([url]),
        evaluation_pipeline=eval_pipeline,
        candidate_factory=lambda: candidate_obj,
        run_times=["00:00"],
        enabled=True,
    )

    original_converter = JobRepository.to_job_posting
    with patch.object(
        JobRepository,
        "to_job_posting",
        autospec=True,
        side_effect=original_converter,
    ) as converter:
        ran = await scheduler.run_once()

    assert ran is True
    converter.assert_called_once()
    assert isinstance(converter.call_args.args[1], Job)
    assert eval_pipeline.evaluate_job.call_count == 1
    evaluated_job = eval_pipeline.evaluate_job.call_args.args[1]
    assert isinstance(evaluated_job, JobPosting)
    assert evaluated_job.job_id == "provider-1"
    assert evaluated_job.title == "Senior Python Engineer"
    assert evaluated_job.requirements[0].description == "Python"
    assert evaluated_job.raw_description == "Build backend services in Python."
    assert eval_pipeline.evaluate_job.call_args.kwargs["persisted_job_id"] == persisted_job_id


@pytest.mark.asyncio
@pytest.mark.parametrize("normalized_payload", [None, {"not": "valid"}])
async def test_scheduler_handles_invalid_normalized_payload_as_per_job_failure(
    normalized_payload,
):
    import uuid
    with get_session() as session:
        url = f"https://example/{uuid.uuid4().hex}"
        job = Job(provider="p", provider_job_id="1", canonical_url=url, title="T1", company="C", status=JobStatus.NEW, normalized_payload=normalized_payload)
        session.add(job)
        session.commit()

    eval_pipeline = MagicMock()
    eval_pipeline.evaluate_job = MagicMock()

    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        ingestion_pipeline=DummyIngestionPipelineWithPersisted([url]),
        evaluation_pipeline=eval_pipeline,
        candidate_factory=lambda: SimpleNamespace(candidate_id="cand-1"),
        run_times=["00:00"],
        enabled=True,
    )

    ran = await scheduler.run_once()

    assert ran is True
    assert eval_pipeline.evaluate_job.call_count == 0


@pytest.mark.asyncio
async def test_scheduler_skips_evaluation_when_no_candidate():
    eval_pipeline = MagicMock()
    eval_pipeline.evaluate_job = MagicMock()

    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        ingestion_pipeline=DummyIngestionPipelineWithPersisted(),
        evaluation_pipeline=eval_pipeline,
        candidate_factory=lambda: None,
        run_times=["00:00"],
        enabled=True,
    )

    ran = await scheduler.run_once()

    assert ran is True
    assert eval_pipeline.evaluate_job.call_count == 0


@pytest.mark.asyncio
async def test_scheduler_caps_orders_spaces_and_continues_evaluation_attempts(
    monkeypatch,
    caplog,
):
    import uuid

    caplog.set_level("INFO", logger="app.services.scheduler")
    urls = [f"https://example/{uuid.uuid4().hex}" for _ in range(4)]
    with get_session() as session:
        session.add_all(
            [
                Job(
                    provider="p",
                    provider_job_id=str(index),
                    canonical_url=url,
                    title=f"T{index}",
                    company="C",
                    status=JobStatus.NEW,
                    normalized_payload=_normalized_payload(f"provider-{index}", url),
                )
                for index, url in enumerate(urls)
            ]
        )
        session.commit()

    eval_pipeline = MagicMock()
    eval_pipeline.evaluate_job.side_effect = [None, RuntimeError("failed"), None]
    sleep = AsyncMock()
    monkeypatch.setattr(settings, "MAX_EVALUATIONS_PER_RUN", 3)
    monkeypatch.setattr(settings, "EVALUATION_DELAY_SECONDS", 2)
    monkeypatch.setattr("app.services.scheduler.asyncio.sleep", sleep)
    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        ingestion_pipeline=DummyIngestionPipelineWithPersisted(urls),
        evaluation_pipeline=eval_pipeline,
        candidate_factory=lambda: SimpleNamespace(candidate_id="cand-1"),
        enabled=True,
    )

    ran = await scheduler.run_once()

    assert ran is True
    evaluated_ids = [call.args[1].job_id for call in eval_pipeline.evaluate_job.call_args_list]
    assert evaluated_ids == ["provider-0", "provider-1", "provider-2"]
    assert sleep.await_args_list == [((2,),), ((2,),)]
    assert "evaluation deferred for 1 jobs due to per-run cap" in caplog.text
    assert scheduler.last_run_summary is not None
    assert scheduler.last_run_summary.evaluated == 2
    assert scheduler.last_run_summary.deferred == 1
    assert scheduler.last_run_summary.failed == 1


@pytest.mark.asyncio
async def test_scheduler_cap_one_has_no_trailing_delay(monkeypatch):
    import uuid

    urls = [f"https://example/{uuid.uuid4().hex}" for _ in range(2)]
    with get_session() as session:
        session.add_all(
            [
                Job(
                    provider="p",
                    provider_job_id=str(index),
                    canonical_url=url,
                    title=f"T{index}",
                    company="C",
                    status=JobStatus.NEW,
                    normalized_payload=_normalized_payload(f"provider-{index}", url),
                )
                for index, url in enumerate(urls)
            ]
        )
        session.commit()

    eval_pipeline = MagicMock()
    sleep = AsyncMock()
    monkeypatch.setattr(settings, "MAX_EVALUATIONS_PER_RUN", 1)
    monkeypatch.setattr(settings, "EVALUATION_DELAY_SECONDS", 5)
    monkeypatch.setattr("app.services.scheduler.asyncio.sleep", sleep)
    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: MagicMock(),
        ingestion_pipeline=DummyIngestionPipelineWithPersisted(urls),
        evaluation_pipeline=eval_pipeline,
        candidate_factory=lambda: SimpleNamespace(candidate_id="cand-1"),
        enabled=True,
    )

    await scheduler.run_once()

    assert eval_pipeline.evaluate_job.call_count == 1
    sleep.assert_not_awaited()
