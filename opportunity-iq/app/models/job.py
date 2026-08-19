"""
Normalized Job Posting Domain Models for Opportunity IQ.
Pydantic v2 schemas representing a standardized, source-agnostic job posting extracted
from Applicant Tracking Systems (ATS) such as Greenhouse, Lever, LinkedIn, or Workday.
"""

from datetime import date, datetime
from enum import Enum
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field, HttpUrl, ConfigDict, field_validator


class WorkplaceType(str, Enum):
    """Workplace arrangement type."""
    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"


class ATSSourcePlatform(str, Enum):
    """Supported ATS and job board source platforms."""
    NAUKRI = "naukri"
    GREENHOUSE = "greenhouse"
    LEVER = "lever"
    LINKEDIN = "linkedin"
    WORKDAY = "workday"
    CUSTOM_URL = "custom_url"
    MANUAL_ENTRY = "manual_entry"


class SalaryPeriod(str, Enum):
    """Salary payment frequency period."""
    YEARLY = "yearly"
    HOURLY = "hourly"
    MONTHLY = "monthly"


class SalaryRange(BaseModel):
    """Compensation range details for a job posting."""

    model_config = ConfigDict(extra="ignore")

    min_salary: Optional[float] = Field(
        default=None, ge=0.0, description="Minimum base salary bound"
    )
    max_salary: Optional[float] = Field(
        default=None, ge=0.0, description="Maximum base salary bound"
    )
    currency: str = Field(
        default="USD", description="Currency code (e.g. USD, EUR, GBP)"
    )
    period: SalaryPeriod = Field(
        default=SalaryPeriod.YEARLY, description="Payment period frequency"
    )

    @field_validator("max_salary")
    @classmethod
    def validate_salary_bounds(cls, v: Optional[float], info: Any) -> Optional[float]:
        """Validate that max_salary is greater than or equal to min_salary if both exist."""
        min_salary = info.data.get("min_salary")
        if v is not None and min_salary is not None and v < min_salary:
            raise ValueError("max_salary cannot be less than min_salary")
        return v


class ATSSourceInfo(BaseModel):
    """Source provenance and extraction metadata for an ingested job posting."""

    model_config = ConfigDict(extra="ignore")

    platform: ATSSourcePlatform = Field(
        ..., description="ATS source platform identifier"
    )
    external_job_id: Optional[str] = Field(
        default=None, description="Native job posting ID on the source platform"
    )
    original_url: Optional[HttpUrl] = Field(
        default=None, description="Direct URL to the job listing page"
    )
    scraped_at: datetime = Field(
        default_factory=datetime.utcnow, description="UTC timestamp when job was ingested"
    )


class JobRequirement(BaseModel):
    """Granular requirement criterion extracted from job description."""

    model_config = ConfigDict(extra="ignore")

    category: str = Field(
        default="General",
        description="Category classification (e.g. 'Language', 'Framework', 'Domain', 'Degree')",
    )
    description: str = Field(
        ..., description="Requirement statement or skill description"
    )
    is_mandatory: bool = Field(
        default=True,
        description="True if strict required prerequisite; False if preferred/nice-to-have",
    )
    min_years_experience: Optional[float] = Field(
        default=None, ge=0.0, description="Specific years of experience requested for this skill"
    )


class JobPosting(BaseModel):
    """
    Normalized, source-agnostic Job Posting domain model.
    Standardizes job postings across Greenhouse, Lever, LinkedIn, and manual uploads.
    """

    model_config = ConfigDict(extra="ignore")

    job_id: str = Field(
        ..., description="Unique internal job posting UUID"
    )
    title: str = Field(
        ..., min_length=1, description="Official job title"
    )
    company_name: str = Field(
        ..., min_length=1, description="Hiring organization name"
    )
    department: Optional[str] = Field(
        default=None, description="Business unit or engineering department"
    )
    location: str = Field(
        ..., description="Primary job location or 'Remote'"
    )
    workplace_type: Optional[WorkplaceType] = Field(
        default=None, description="Remote, Hybrid, or Onsite specification"
    )
    employment_type: Optional[str] = Field(
        default=None, description="Employment arrangement (full_time, contract, etc.)"
    )
    salary_range: Optional[SalaryRange] = Field(
        default=None, description="Advertised compensation range"
    )
    raw_description: str = Field(
        ..., min_length=1, description="Original unparsed text or HTML job description"
    )
    clean_description: Optional[str] = Field(
        default=None, description="Processed plain text markdown description"
    )
    key_responsibilities: List[str] = Field(
        default_factory=list, description="Extracted core job responsibilities"
    )
    requirements: List[JobRequirement] = Field(
        default_factory=list, description="Parsed structured requirements list"
    )
    required_skills: List[str] = Field(
        default_factory=list, description="List of mandatory technical and soft skills"
    )
    preferred_skills: List[str] = Field(
        default_factory=list, description="List of optional / bonus skills"
    )
    min_years_experience: Optional[float] = Field(
        default=None, ge=0.0, description="Minimum overall years of experience required"
    )
    required_education: Optional[str] = Field(
        default=None, description="Minimum education credential requested (e.g. 'Bachelor\\'s in CS')"
    )
    application_url: Optional[HttpUrl] = Field(
        default=None, description="Direct application URL when available"
    )
    posted_date: Optional[date] = Field(
        default=None, description="Published date for the job posting"
    )
    source_info: ATSSourceInfo = Field(
        ..., description="ATS source provenance details"
    )
    is_active: bool = Field(
        default=True, description="Flag indicating if posting is active for application"
    )
    created_at: datetime = Field(
        default_factory=datetime.utcnow, description="System creation timestamp"
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict, description="Arbitrary extension payload"
    )


class IngestionResult(BaseModel):
    """
    Summary report of an ingestion pipeline run.
    """
    jobs_fetched: int = Field(default=0, description="Total jobs fetched from the provider")
    jobs_normalized: int = Field(default=0, description="Jobs successfully normalized")
    jobs_deduplicated: int = Field(default=0, description="Jobs remaining after deduplication")
    jobs_inserted: int = Field(default=0, description="New jobs inserted into the database")
    jobs_updated: int = Field(default=0, description="Existing jobs updated in the database")
    jobs_failed: int = Field(default=0, description="Jobs that failed to process or store")
    processing_time_ms: int = Field(default=0, description="Total time taken for the ingestion run in milliseconds")
    # List of persisted job canonical URLs (new or updated) produced by the run.
    persisted_jobs: List[str] = Field(default_factory=list, description="Canonical URLs of jobs successfully persisted")
