"""
Pydantic schemas for the Job API.
"""
import uuid
from datetime import datetime
from typing import Optional, Any, Dict

from pydantic import BaseModel, ConfigDict


class JobResponse(BaseModel):
    """
    Schema for listing active jobs with core metadata.
    """
    id: uuid.UUID
    title: str
    company: str
    location: Optional[str] = None
    status: str
    priority: Optional[str] = None
    overall_decision: Optional[str] = None
    canonical_url: str
    application_url: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    evaluated_at: Optional[datetime] = None
    applied_at: Optional[datetime] = None
    archived_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class JobDetailResponse(JobResponse):
    """
    Schema for a single job containing full evaluation reports.
    """
    eligibility_result: Optional[Dict[str, Any]] = None
    fit_result: Optional[Dict[str, Any]] = None
    evaluation_json: Optional[Dict[str, Any]] = None


class JobStatusUpdateRequest(BaseModel):
    """Request payload for updating a job status."""

    status: str


class PaginatedJobResponse(BaseModel):
    """Paginated response wrapper for job listings."""

    items: list[JobResponse]
    page: int
    limit: int
    total: int

    model_config = ConfigDict(from_attributes=True)
