import pytest
from datetime import date
from unittest.mock import patch

from app.models.job import JobPosting, ATSSourceInfo, ATSSourcePlatform, SalaryRange, SalaryPeriod
from app.services.job_deduplicator import (
    deduplicate_jobs,
    JobDeduplicationError,
    _normalize_url_for_dedup,
)


def make_job(
    job_id: str = "test-uuid-123",
    title: str = "Software Engineer",
    company: str = "TestCorp",
    location: str = "Remote",
    raw_desc: str = "We are looking for a software engineer.",
    app_url: str | None = None,
    original_url: str | None = None,
    ext_id: str | None = None,
    salary: SalaryRange | None = None,
    posted_date: date | None = None,
) -> JobPosting:
    return JobPosting(
        job_id=job_id,
        title=title,
        company_name=company,
        location=location,
        raw_description=raw_desc,
        application_url=app_url,
        posted_date=posted_date,
        salary_range=salary,
        source_info=ATSSourceInfo(
            platform=ATSSourcePlatform.NAUKRI,
            external_job_id=ext_id,
            original_url=original_url,
        ),
    )


def test_normalize_url_for_dedup():
    assert _normalize_url_for_dedup("http://example.com/job?utm_source=test") == "example.com/job"
    assert _normalize_url_for_dedup("https://example.com/job/") == "example.com/job"
    assert _normalize_url_for_dedup("Example.com/job?foo=bar") == "example.com/job"
    assert _normalize_url_for_dedup(None) == ""
    assert _normalize_url_for_dedup("") == ""
    assert _normalize_url_for_dedup("   ") == ""


def test_same_provider_job_id_is_duplicate():
    job1 = make_job(job_id="1", title="Engineer", company="Corp", ext_id="naukri-42", raw_desc="a")
    job2 = make_job(job_id="2", title="Different Title", company="Other", ext_id="naukri-42", raw_desc="a longer description")

    result = deduplicate_jobs([job1, job2])

    assert len(result) == 1
    assert result[0].job_id == "2"


def test_same_canonical_url_is_duplicate():
    job1 = make_job(job_id="1", title="Engineer", company="Corp A", app_url="https://example.com/apply/123/?utm=foo", raw_desc="short")
    job2 = make_job(job_id="2", title="Engineer", company="Corp B", app_url="http://example.com/apply/123", raw_desc="longer description here")

    result = deduplicate_jobs([job1, job2])

    assert len(result) == 1
    assert result[0].job_id == "2"


def test_different_naukri_ids_same_company_title_location_not_duplicate():
    job1 = make_job(job_id="1", title="Engineer", company="Corp", location="NYC", ext_id="ext-1", raw_desc="a")
    job2 = make_job(job_id="2", title="Engineer", company="Corp", location="NYC", ext_id="ext-2", raw_desc="a")

    result = deduplicate_jobs([job1, job2])

    assert len(result) == 2


def test_different_urls_same_company_title_location_not_duplicate():
    job1 = make_job(job_id="1", title="Engineer", company="Corp", location="NYC", ext_id="ext-1", app_url="https://example.com/a", raw_desc="a")
    job2 = make_job(job_id="2", title="Engineer", company="Corp", location="NYC", ext_id="ext-2", app_url="https://example.com/b", raw_desc="a")

    result = deduplicate_jobs([job1, job2])

    assert len(result) == 2


def test_missing_location_does_not_create_false_duplicate():
    job1 = make_job(job_id="1", title="Dev", company="Startup", location="Boston", ext_id="ext-1", raw_desc="a")
    job2 = make_job(job_id="2", title="Dev", company="Startup", location="", ext_id="ext-2", raw_desc="a")

    result = deduplicate_jobs([job1, job2])

    assert len(result) == 2


def test_exact_repeated_posting_still_deduplicates():
    job1 = make_job(
        job_id="1",
        title="Engineer",
        company="Corp",
        location="Remote",
        ext_id="ext-9",
        original_url="https://www.naukri.com/job/abc",
        app_url="https://www.naukri.com/apply/abc",
        raw_desc="a",
    )
    job2 = make_job(
        job_id="2",
        title="Engineer",
        company="Corp",
        location="Remote",
        ext_id="ext-9",
        original_url="https://www.naukri.com/job/abc",
        app_url="https://www.naukri.com/apply/abc",
        raw_desc="a much longer description",
    )

    result = deduplicate_jobs([job1, job2])

    assert len(result) == 1
    assert result[0].job_id == "2"


def test_empty_list():
    assert deduplicate_jobs([]) == []


@patch("app.services.job_deduplicator.logger.info")
def test_logging(mock_logger_info):
    job1 = make_job(job_id="1", ext_id="a")
    job2 = make_job(job_id="2", ext_id="a")

    deduplicate_jobs([job1, job2])

    assert mock_logger_info.call_count >= 3
    calls = [call.args[0] for call in mock_logger_info.mock_calls]
    assert "Deduplication started" in calls
    assert "Duplicate detected" in calls


def test_exception_handling():
    with patch("app.services.job_deduplicator._are_duplicates", side_effect=Exception("Test Error")):
        job1 = make_job(job_id="1")
        job2 = make_job(job_id="2")

        with pytest.raises(JobDeduplicationError) as exc_info:
            deduplicate_jobs([job1, job2])

        assert "Error during job deduplication" in str(exc_info.value)
