"""
Database models for OpportunityIQ.
"""
import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Enum, String, DateTime, func, JSON, Boolean, Float, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID

from app.db.database import Base


class JobStatus(str, enum.Enum):
    """Lifecycle statuses for a job posting."""
    NEW = "NEW"
    ACTIVE = "ACTIVE"
    APPLIED = "APPLIED"
    IGNORED = "IGNORED"
    EXPIRED = "EXPIRED"
    ARCHIVED = "ARCHIVED"


class Job(Base):
    """
    SQLAlchemy model representing a Job Posting.
    """
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, index=True
    )
    
    # Source constraints
    provider: Mapped[str] = mapped_column(String, index=True)
    provider_job_id: Mapped[str] = mapped_column(String, index=True)
    
    # URLs
    canonical_url: Mapped[str] = mapped_column(String, unique=True, index=True)
    application_url: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    
    # Core Metadata
    title: Mapped[str] = mapped_column(String)
    company: Mapped[str] = mapped_column(String, index=True)
    location: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    employment_type: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    workplace_type: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    experience_level: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    
    # Salary
    salary_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    salary_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    salary_currency: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    
    # Timestamps
    posted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    applied_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    # Application State
    status: Mapped[JobStatus] = mapped_column(
        Enum(JobStatus, name="job_status_enum", create_type=False),
        default=JobStatus.NEW,
        index=True
    )
    priority: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    overall_decision: Mapped[Optional[str]] = mapped_column(String, nullable=True, index=True)
    eligibility_result: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    fit_result: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    evaluation_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    evaluated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Complete normalized domain payload used to reconstruct a JobPosting for evaluation.
    normalized_payload: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    
    # Audit
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        server_default=func.now(),
        server_onupdate=func.now()
    )

    def __repr__(self) -> str:
        return f"<Job {self.id} {self.company} - {self.title}>"


class Candidate(Base):
    """SQLAlchemy model representing a persisted candidate profile."""

    __tablename__ = "candidates"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4, index=True)
    candidate_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    profile_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        server_default=func.now(),
        server_onupdate=func.now(),
    )

    def __repr__(self) -> str:
        return f"<Candidate {self.id} {self.candidate_id}>"
