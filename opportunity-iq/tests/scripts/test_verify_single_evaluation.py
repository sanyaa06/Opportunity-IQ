from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.config import settings
from app.models.job import JobPosting
from app.main import _create_evaluation_pipeline
from scripts.verify_single_evaluation import (
    _evaluate_with_branch_evidence,
    _is_naukri_job_by_choice,
    _rank_job,
    _select_job,
)


def _candidate():
    return SimpleNamespace(
        experience=[
            SimpleNamespace(
                start_date=date(2020, 1, 1),
                end_date=date(2024, 1, 1),
            )
        ],
        skills=[SimpleNamespace(name="Python"), SimpleNamespace(name="SQL")],
        education=[
            SimpleNamespace(
                degree="Bachelor of Technology",
                field_of_study="Computer Science",
            )
        ],
        preferred_locations=["Remote", "Bengaluru"],
        personal_info=SimpleNamespace(location="Bengaluru"),
    )


def _job(
    *,
    job_id: str,
    title: str,
    minimum_experience: float | None,
    company: str = "Real Company",
    url: str | None = None,
) -> JobPosting:
    original_url = url or f"https://www.naukri.com/job-listings-{job_id}"
    return JobPosting(
        job_id=job_id,
        title=title,
        company_name=company,
        location="Remote",
        raw_description="Build Python services and SQL data pipelines.",
        required_skills=["Python", "SQL"],
        min_years_experience=minimum_experience,
        source_info={
            "platform": "naukri",
            "external_job_id": job_id,
            "original_url": original_url,
        },
    )


def _persisted(job: JobPosting, orm_id: str, canonical_url: str | None = None):
    return SimpleNamespace(
        id=orm_id,
        provider="naukri",
        provider_job_id=job.job_id,
        canonical_url=canonical_url or str(job.source_info.original_url),
        application_url=None,
        reconstructed_job=job,
    )


def _select_from_rows(
    rows,
    *,
    indexed_ids: set[str],
    requested_job_id: str | None = None,
):
    repository = MagicMock()
    repository.get_jobs_by_filters.return_value = rows
    repository.to_job_posting.side_effect = lambda row: row.reconstructed_job
    session_context = MagicMock()
    session_context.__enter__.return_value = MagicMock()
    vector_store = MagicMock()

    def count(**kwargs):
        condition = kwargs["count_filter"].must[0]
        return SimpleNamespace(count=int(condition.match.value in indexed_ids))

    vector_store.count.side_effect = count
    with patch(
        "scripts.verify_single_evaluation.get_session",
        return_value=session_context,
    ), patch(
        "scripts.verify_single_evaluation.JobRepository",
        return_value=repository,
    ):
        choice = _select_job(
            _candidate(),
            requested_job_id,
            vector_store=vector_store,
        )
    return choice, vector_store


def test_rank_job_prefers_plausibly_eligible_role():
    candidate = _candidate()
    junior_job = _job(
        job_id="junior",
        title="Junior Data Engineer",
        minimum_experience=1,
    )
    senior_job = _job(
        job_id="senior",
        title="Senior Data Engineering Manager",
        minimum_experience=10,
    )

    junior_score, junior_reason = _rank_job(candidate, junior_job)
    senior_score, _ = _rank_job(candidate, senior_job)

    assert junior_score > senior_score
    assert "entry-level title signal" in junior_reason
    assert "2 explicit required-skill overlaps" in junior_reason


def test_rank_job_is_deterministic():
    candidate = _candidate()
    job = _job(job_id="job-1", title="Data Engineer", minimum_experience=None)

    assert _rank_job(candidate, job) == _rank_job(candidate, job)


def test_synthetic_example_row_is_excluded(capsys):
    synthetic = _job(
        job_id="provider-0",
        title="Data Engineer",
        minimum_experience=None,
        company="Data Co",
        url="https://example.com/jobs/fixture",
    )
    real = _job(
        job_id="naukri-real-1",
        title="Associate Data Engineer",
        minimum_experience=1,
    )

    choice, vector_store = _select_from_rows(
        [
            _persisted(synthetic, "synthetic-orm", "https://example/fixture"),
            _persisted(real, "real-orm"),
        ],
        indexed_ids={"synthetic-orm", "real-orm"},
    )

    assert choice.orm_id == "real-orm"
    assert "skipped_synthetic_job: synthetic-orm" in capsys.readouterr().out
    assert vector_store.count.call_count == 1


def test_real_naukri_row_is_eligible_for_selection():
    job = _job(
        job_id="naukri-real-2",
        title="Graduate Software Engineer",
        minimum_experience=0,
    )

    choice, _ = _select_from_rows(
        [_persisted(job, "indexed-real-orm")],
        indexed_ids={"indexed-real-orm"},
    )

    assert choice.orm_id == "indexed-real-orm"
    assert _is_naukri_job_by_choice(choice) is True


def test_unindexed_row_is_skipped_and_indexed_row_remains_selectable(capsys):
    unindexed = _job(
        job_id="naukri-unindexed",
        title="Junior Python Engineer",
        minimum_experience=0,
    )
    indexed = _job(
        job_id="naukri-indexed",
        title="Data Engineer",
        minimum_experience=2,
    )

    choice, vector_store = _select_from_rows(
        [
            _persisted(unindexed, "unindexed-orm"),
            _persisted(indexed, "indexed-orm"),
        ],
        indexed_ids={"indexed-orm"},
    )

    assert choice.orm_id == "indexed-orm"
    assert "skipped_unindexed_job: unindexed-orm" in capsys.readouterr().out
    assert vector_store.count.call_count == 2
    for call in vector_store.count.call_args_list:
        assert call.kwargs["collection_name"] == settings.QDRANT_COLLECTION_NAME
        assert call.kwargs["exact"] is True
        condition = call.kwargs["count_filter"].must[0]
        assert condition.key == "job_id"
        assert condition.match.value in {"unindexed-orm", "indexed-orm"}


def test_explicit_unindexed_job_fails_before_evaluation():
    job = _job(
        job_id="requested-domain-id",
        title="Associate Engineer",
        minimum_experience=1,
    )

    with patch(
        "scripts.verify_single_evaluation._create_evaluation_pipeline"
    ) as pipeline_factory:
        with pytest.raises(RuntimeError, match="has no indexed Qdrant chunks"):
            _select_from_rows(
                [_persisted(job, "requested-orm-id")],
                indexed_ids=set(),
                requested_job_id="requested-domain-id",
            )

    pipeline_factory.assert_not_called()


def test_preselection_does_not_construct_pipeline_or_call_groq():
    job = _job(
        job_id="indexed-domain-id",
        title="Junior Engineer",
        minimum_experience=0,
    )

    with patch(
        "scripts.verify_single_evaluation._create_evaluation_pipeline"
    ) as pipeline_factory:
        choice, _ = _select_from_rows(
            [_persisted(job, "indexed-orm-id")],
            indexed_ids={"indexed-orm-id"},
        )

    assert choice.orm_id == "indexed-orm-id"
    pipeline_factory.assert_not_called()


def test_verification_passes_persisted_identity_to_pipeline():
    pipeline = MagicMock()
    pipeline.evaluate_job.return_value = MagicMock()
    job = _job(job_id="domain-job-id", title="Data Engineer", minimum_experience=None)

    with patch(
        "scripts.verify_single_evaluation._create_evaluation_pipeline",
        return_value=pipeline,
    ) as pipeline_factory:
        _evaluate_with_branch_evidence(
            _candidate(),
            job,
            "persisted-orm-uuid",
        )

    pipeline.evaluate_job.assert_called_once_with(
        _candidate(),
        job,
        persisted_job_id="persisted-orm-uuid",
    )
    pipeline_factory.assert_called_once_with(vector_store=None)
    assert job.job_id == "domain-job-id"


def test_verification_pipeline_builder_uses_configured_retriever():
    qdrant_client = MagicMock()

    pipeline = _create_evaluation_pipeline(vector_store=qdrant_client)

    assert pipeline.job_retriever is not None
    assert pipeline.job_retriever.vector_store is qdrant_client
