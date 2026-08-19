"""Tests for the job normalization layer."""

from datetime import date

from app.models.job import ATSSourcePlatform, JobPosting, WorkplaceType
from app.services.job_normalizer import normalize_job


def test_normalize_job_converts_naukri_payload_into_job_posting():
    raw_job = {
        "source": "naukri",
        "job_id": "nk-123",
        "title": "Backend Developer",
        "company": "Example Corp",
        "location": "Bengaluru, India",
        "description": "Build APIs and maintain services.",
        "responsibilities": ["Design APIs", "Ship features"],
        "requirements": ["Python", "SQL"],
        "preferred_skills": ["AWS"],
        "salary": "₹10-15 LPA",
        "experience": "3-5 Yrs",
        "employment_type": "Full Time",
        "workplace_type": "Hybrid",
        "posted": "2024-01",
        "url": "www.naukri.com/job-123",
        "application_url": "github.com/apply",
    }

    job = normalize_job(raw_job)

    assert isinstance(job, JobPosting)
    assert job.job_id == "nk-123"
    assert job.source_info.platform == ATSSourcePlatform.NAUKRI
    assert str(job.source_info.original_url) == "https://www.naukri.com/job-123"
    assert str(job.application_url) == "https://github.com/apply"
    assert job.workplace_type == WorkplaceType.HYBRID
    assert job.employment_type == "full_time"
    assert job.min_years_experience == 3.0
    assert job.posted_date == date(2024, 1, 1)
    assert job.salary_range is not None
    assert job.salary_range.min_salary == 1000000.0
    assert job.salary_range.max_salary == 1500000.0
    assert job.salary_range.currency == "INR"
    assert job.salary_range.period.value == "yearly"

    round_tripped = JobPosting.model_validate(job.model_dump(mode="json"))
    assert round_tripped.job_id == job.job_id


def test_normalize_job_preserves_missing_optional_fields_and_handles_malformed_dates():
    raw_job = {
        "source": "naukri",
        "title": "Data Engineer",
        "company": "Example Corp",
        "location": "Remote",
        "raw_description": "Build data pipelines.",
        "salary": None,
        "posted": "yesterday",
        "experience": "3-5 Yrs",
        "workplace_type": None,
        "employment_type": None,
        "application_url": "",
        "url": "www.example.com/job-456",
    }

    job = normalize_job(raw_job)

    assert str(job.source_info.original_url) == "https://www.example.com/job-456"
    assert job.application_url is None
    assert job.posted_date is None
    assert job.metadata["posted_text"] == "yesterday"
    assert job.key_responsibilities == []
    assert job.requirements == []
    assert job.preferred_skills == []
    assert job.workplace_type is None
    assert job.employment_type is None


def test_normalize_salary_handles_reversed_numeric_order():
    raw_job = {
        "source": "naukri",
        "title": "Senior Engineer",
        "company": "Example Corp",
        "location": "Bengaluru, India",
        "raw_description": "Example",
        # problematic format where larger number appears first
        "salary": "5-3 LPA",
        "posted": "2024-01",
        "url": "www.naukri.com/job-999",
    }

    job = normalize_job(raw_job)

    assert job.salary_range is not None
    # 5 LPA = 500000, 3 LPA = 300000 -> ensure min <= max
    assert job.salary_range.min_salary == 300000.0
    assert job.salary_range.max_salary == 500000.0
    assert job.salary_range.currency == "INR"


def test_normalize_salary_handles_mixed_inr_and_lakh_formats():
    raw_job = {
        "source": "naukri",
        "title": "Senior Engineer",
        "company": "Example Corp",
        "location": "Bengaluru, India",
        "raw_description": "Example",
        "salary": "50,000-3 Lacs PA",
        "posted": "2024-01",
        "url": "www.naukri.com/job-998",
    }

    job = normalize_job(raw_job)

    assert job.salary_range is not None
    assert job.salary_range.min_salary == 50000.0
    assert job.salary_range.max_salary == 300000.0
    assert job.salary_range.currency == "INR"


def test_normalize_salary_handles_absolute_inr_range():
    raw_job = {
        "source": "naukri",
        "title": "Senior Engineer",
        "company": "Example Corp",
        "location": "Bengaluru, India",
        "raw_description": "Example",
        "salary": "50,000-80,000 PA",
        "posted": "2024-01",
        "url": "www.naukri.com/job-997",
    }

    job = normalize_job(raw_job)

    assert job.salary_range is not None
    assert job.salary_range.min_salary == 50000.0
    assert job.salary_range.max_salary == 80000.0
    assert job.salary_range.currency == "INR"
