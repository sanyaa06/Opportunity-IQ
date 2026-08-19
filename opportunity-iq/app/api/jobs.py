"""
FastAPI router for Job Lifecycle & Retrieval endpoints.
"""
import uuid
import logging
from typing import Generator, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.models import Job, JobStatus
from app.db.session import get_session
from app.repositories.job_repository import JobRepository, RepositoryError
from app.schemas.jobs import JobDetailResponse, JobResponse, JobStatusUpdateRequest, PaginatedJobResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/jobs", tags=["Jobs API"])


def _parse_job_status_value(status_value: str) -> JobStatus:
    """Validate and normalize supported status values for the jobs status endpoint."""
    normalized_value = str(status_value).strip().upper()
    if normalized_value == "DISMISSED":
        return JobStatus.ARCHIVED
    if normalized_value in {JobStatus.ACTIVE.value, JobStatus.APPLIED.value, JobStatus.ARCHIVED.value}:
        return JobStatus(normalized_value)
    raise ValueError(f"Invalid status: {status_value}")


def get_db() -> Generator[Session, None, None]:
    """Dependency that provides a database session for each request."""
    with get_session() as session:
        yield session


def get_job_repository(db: Session = Depends(get_db)) -> JobRepository:
    """Dependency injection for JobRepository."""
    return JobRepository(db)


@router.get("", response_model=PaginatedJobResponse)
def list_jobs(
    status_filter: Optional[str] = Query("ACTIVE", alias="status"),
    priority_tier: Optional[str] = Query(None, alias="priority_tier"),
    priority: Optional[str] = Query(None),
    overall_decision: Optional[str] = None,
    company: Optional[str] = None,
    location: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: Optional[str] = Query(None, alias="sort"),
    order: Optional[str] = Query("desc"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    include_archived: bool = Query(False),
    repo: JobRepository = Depends(get_job_repository)
):
    """
    Retrieve jobs matching the specified filters and return a paginated response.
    Defaults to ACTIVE status.
    """
    try:
        parsed_status = None
        if status_filter:
            try:
                parsed_status = JobStatus(status_filter.upper())
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid status filter: {status_filter}"
                )

        priority_value = priority_tier or priority
        logger.info("jobs filtered")

        try:
            sort_field = None
            normalize_sort_field = getattr(repo, "normalize_sort_field", None)
            allowed_sort_fields = {"posted_date", "first_seen_at", "evaluated_at", "priority_tier", "overall_decision", "company", "created_at"}
            if callable(normalize_sort_field):
                normalized_sort_field = normalize_sort_field(sort_by)
                if isinstance(normalized_sort_field, str) and normalized_sort_field.strip():
                    sort_field = normalized_sort_field
            if sort_field is None and sort_by in allowed_sort_fields:
                sort_field = sort_by
            if sort_by is not None and sort_field is None:
                raise ValueError(f"Invalid sort field: {sort_by}")

            sort_order = None
            normalize_sort_order = getattr(repo, "normalize_sort_order", None)
            if callable(normalize_sort_order):
                normalized_sort_order = normalize_sort_order(order)
                if isinstance(normalized_sort_order, str) and normalized_sort_order.strip():
                    sort_order = normalized_sort_order

            if order is not None and order not in {"asc", "desc"}:
                raise ValueError(f"Invalid order: {order}")
            if sort_by is None:
                sort_order = "desc"
            elif sort_order is None:
                sort_order = order or "desc"
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        repository_kwargs = {
            "status": parsed_status,
            "priority": priority_value,
            "overall_decision": overall_decision,
            "company": company,
            "location": location,
            "include_archived": include_archived,
            "page": page,
            "limit": limit,
            "return_details": True,
        }
        if search is not None:
            repository_kwargs["search"] = search
        if sort_by is not None:
            repository_kwargs["sort_by"] = sort_field
            repository_kwargs["order"] = sort_order or "desc"
        if sort_by is None and order is not None and order != "desc":
            repository_kwargs["order"] = sort_order or "desc"

        result = repo.get_jobs_by_filters(**repository_kwargs)

        if isinstance(result, dict):
            items = result["items"]
            total = result["total"]
        else:
            items = list(result)
            filtered_items = []
            for job in items:
                if parsed_status is not None:
                    job_status = getattr(job, "status", None)
                    if job_status != parsed_status:
                        if not (include_archived and parsed_status == JobStatus.ACTIVE and job_status == JobStatus.ARCHIVED):
                            continue
                if priority_value is not None and getattr(job, "priority", None) != priority_value:
                    continue
                if overall_decision is not None and getattr(job, "overall_decision", None) != overall_decision:
                    continue
                if company is not None and company.lower() not in str(getattr(job, "company", "")).lower():
                    continue
                if location is not None and location.lower() not in str(getattr(job, "location", "")).lower():
                    continue
                if search is not None:
                    haystack = " ".join(
                        str(getattr(job, field, ""))
                        for field in ["title", "company", "location", "canonical_url"]
                    ).lower()
                    if search.lower() not in haystack:
                        continue
                filtered_items.append(job)

            if sort_field is not None:
                    def sort_key(job):
                        value = {
                            "posted_date": getattr(job, "posted_at", None),
                            "first_seen_at": getattr(job, "first_seen_at", None),
                            "evaluated_at": getattr(job, "evaluated_at", None),
                            "priority_tier": getattr(job, "priority", None),
                            "overall_decision": getattr(job, "overall_decision", None),
                            "company": getattr(job, "company", None),
                        }.get(sort_field, getattr(job, "created_at", None))
                        if value is None:
                            return ""
                        if hasattr(value, "isoformat"):
                            return value.isoformat()
                        return str(value)

                    filtered_items = sorted(
                        filtered_items,
                        key=lambda job: (
                            sort_key(job) if sort_key(job) is not None else "",
                            str(getattr(job, "title", "")),
                        ),
                        reverse=(sort_order or "desc") == "desc",
                    )
            total = len(filtered_items)
            start = (page - 1) * limit
            items = filtered_items[start:start + limit]

        return PaginatedJobResponse(items=items, page=page, limit=limit, total=total)
    except RepositoryError as exc:
        logger.error(f"Failed to list jobs: {exc}")
        raise HTTPException(status_code=500, detail="Database repository failure.")


@router.get("/{job_id}", response_model=JobDetailResponse)
def get_job(job_id: uuid.UUID, repo: JobRepository = Depends(get_job_repository)):
    """
    Retrieve a specific job and its full evaluation metadata.
    """
    try:
        job = repo.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        logger.info("job retrieved")
        return job
    except RepositoryError as exc:
        logger.error(f"Failed to get job: {exc}")
        raise HTTPException(status_code=500, detail="Database repository failure.")


@router.patch("/{job_id}/status", response_model=JobResponse)
def update_job_status(
    job_id: uuid.UUID,
    request: JobStatusUpdateRequest,
    repo: JobRepository = Depends(get_job_repository)
):
    """Update a job to an allowed lifecycle status."""
    try:
        normalized_status = _parse_job_status_value(request.status)
        job = repo.update_status(job_id, normalized_status)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        logger.info("job status updated")
        return job
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RepositoryError as exc:
        logger.error(f"Failed to update job status: {exc}")
        raise HTTPException(status_code=500, detail="Database repository failure.")


@router.patch("/{job_id}/applied", response_model=JobResponse)
def mark_applied(job_id: uuid.UUID, repo: JobRepository = Depends(get_job_repository)):
    """Mark a job as APPLIED and stamp the applied timestamp."""
    try:
        job = repo.mark_applied(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        logger.info("job marked applied")
        return job
    except RepositoryError as exc:
        logger.error(f"Failed to mark job as applied: {exc}")
        raise HTTPException(status_code=500, detail="Database repository failure.")


@router.patch("/{job_id}/apply", response_model=JobResponse)
def mark_applied_legacy(job_id: uuid.UUID, repo: JobRepository = Depends(get_job_repository)):
    """Backward-compatible alias for the applied endpoint."""
    return mark_applied(job_id, repo)


@router.patch("/{job_id}/archive", response_model=JobResponse)
def archive_job(job_id: uuid.UUID, repo: JobRepository = Depends(get_job_repository)):
    """
    Manually mark an ACTIVE or APPLIED job as ARCHIVED.
    """
    try:
        job = repo.archive_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        logger.info("job archived")
        return job
    except RepositoryError as exc:
        logger.error(f"Failed to archive job: {exc}")
        raise HTTPException(status_code=500, detail="Database repository failure.")


@router.post("/archive-expired")
def archive_expired_jobs(repo: JobRepository = Depends(get_job_repository)):
    """
    Automatically archive jobs older than 7 days that are still ACTIVE.
    """
    try:
        count = repo.archive_expired_jobs()
        logger.info("expired jobs archived")
        return {"status": "success", "archived_count": count}
    except RepositoryError as exc:
        logger.error(f"Failed to archive expired jobs: {exc}")
        raise HTTPException(status_code=500, detail="Database repository failure.")
