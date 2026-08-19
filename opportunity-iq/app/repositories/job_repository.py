"""
Repository for managing Job entities in the database.
"""
import logging
import uuid
from datetime import datetime, timedelta
from typing import Any, List, Mapping, Optional

from sqlalchemy import or_, select, func, case
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from pydantic import ValidationError

from app.db.models import Job, JobStatus
from app.models.evaluation import PriorityTier
from app.models.job import JobPosting

logger = logging.getLogger(__name__)

PRIORITY_TIER_VALUES = tuple(tier.value for tier in PriorityTier)


class DatabaseError(Exception):
    """Base exception for database errors."""
    pass


class RepositoryError(DatabaseError):
    """Exception raised for repository operation failures."""
    pass


class JobRepository:
    """
    Repository handling pure database operations for the Job model.
    """

    def __init__(self, session: Session):
        self.session = session

    def save(self, job: Job) -> Job:
        """Insert a new job into the database."""
        try:
            self.session.add(job)
            self.session.commit()
            self.session.refresh(job)
            logger.info(f"repository save: job inserted (id={job.id})")
            return job
        except SQLAlchemyError as exc:
            self.session.rollback()
            raise RepositoryError(f"Failed to save job: {exc}") from exc

    def update(self, job: Job) -> Job:
        """Update an existing job in the database."""
        try:
            self.session.commit()
            self.session.refresh(job)
            logger.info(f"repository save: job updated (id={job.id})")
            return job
        except SQLAlchemyError as exc:
            self.session.rollback()
            raise RepositoryError(f"Failed to update job: {exc}") from exc

    def get_by_id(self, job_id: uuid.UUID) -> Optional[Job]:
        """Fetch a job by its UUID."""
        try:
            logger.debug(f"repository lookup: by id={job_id}")
            return self.session.get(Job, job_id)
        except SQLAlchemyError as exc:
            raise RepositoryError(f"Failed to get job by id: {exc}") from exc

    def get_job(self, job_id: uuid.UUID) -> Optional[Job]:
        """Alias for get_by_id to match Phase 4 requirements."""
        return self.get_by_id(job_id)

    def find_by_provider_id(self, provider: str, provider_job_id: str) -> Optional[Job]:
        """Find a job by provider and provider's job ID."""
        try:
            logger.debug(f"repository lookup: by provider={provider}, provider_job_id={provider_job_id}")
            stmt = select(Job).where(
                Job.provider == provider,
                Job.provider_job_id == provider_job_id
            )
            return self.session.execute(stmt).scalar_one_or_none()
        except SQLAlchemyError as exc:
            raise RepositoryError(f"Failed to find job by provider ID: {exc}") from exc

    def find_by_canonical_url(self, canonical_url: str) -> Optional[Job]:
        """Find a job by its canonical URL."""
        try:
            logger.debug(f"repository lookup: by canonical_url={canonical_url}")
            stmt = select(Job).where(Job.canonical_url == canonical_url)
            return self.session.execute(stmt).scalar_one_or_none()
        except SQLAlchemyError as exc:
            raise RepositoryError(f"Failed to find job by canonical URL: {exc}") from exc

    def to_job_posting(self, job: Job) -> JobPosting:
        """Reconstruct a validated domain job from its persisted normalized payload."""
        payload = job.normalized_payload
        if not isinstance(payload, Mapping):
            raise RepositoryError(
                f"Job {job.id} has no normalized payload and cannot be evaluated safely"
            )

        try:
            return JobPosting.model_validate(payload)
        except ValidationError as exc:
            raise RepositoryError(
                f"Job {job.id} has an invalid normalized payload"
            ) from exc

    def normalize_sort_field(self, sort_by: Optional[str]) -> Optional[str]:
        """Normalize a requested sort field to a supported repository field name."""
        if sort_by is None:
            return None

        normalized = str(sort_by).strip().lower()
        allowed_fields = {
            "posted_date",
            "first_seen_at",
            "evaluated_at",
            "priority_tier",
            "overall_decision",
            "company",
            "created_at",
        }
        if normalized not in allowed_fields:
            raise ValueError(f"Invalid sort field: {sort_by}")
        return normalized

    def normalize_sort_order(self, order: Optional[str]) -> str:
        """Normalize the requested sort order."""
        normalized = str(order or "desc").strip().lower()
        if normalized not in {"asc", "desc"}:
            raise ValueError(f"Invalid order: {order}")
        return normalized

    def get_jobs_by_filters(
        self,
        status: Optional[JobStatus] = JobStatus.ACTIVE,
        priority: Optional[str] = None,
        overall_decision: Optional[str] = None,
        company: Optional[str] = None,
        location: Optional[str] = None,
        search: Optional[str] = None,
        sort_by: Optional[str] = None,
        order: str = "desc",
        page: int = 1,
        limit: int = 20,
        return_details: bool = False,
        include_archived: bool = False,
    ) -> List[Job] | dict[str, Any]:
        """Get jobs matching the specified filters and pagination settings."""
        try:
            stmt = select(Job)

            if status is not None:
                if include_archived and status == JobStatus.ACTIVE:
                    stmt = stmt.where(or_(Job.status == JobStatus.ACTIVE, Job.status == JobStatus.ARCHIVED))
                else:
                    stmt = stmt.where(Job.status == status)
            if priority is not None:
                stmt = stmt.where(Job.priority == priority)
            if overall_decision is not None:
                stmt = stmt.where(Job.overall_decision == overall_decision)
            if company is not None:
                stmt = stmt.where(Job.company.ilike(f"%{company}%"))
            if location is not None:
                stmt = stmt.where(Job.location.ilike(f"%{location}%"))
            if search:
                search_term = f"%{search}%"
                stmt = stmt.where(
                    or_(
                        Job.title.ilike(search_term),
                        Job.company.ilike(search_term),
                        Job.location.ilike(search_term),
                        Job.canonical_url.ilike(search_term),
                    )
                )

            count_stmt = select(func.count()).select_from(stmt.subquery())
            total = self.session.execute(count_stmt).scalar_one()

            if sort_by == "priority_tier":
                recognized_priority = case(
                    (Job.priority.in_(PRIORITY_TIER_VALUES), 0),
                    else_=1,
                )
                priority_rank = case(
                    {tier: rank for rank, tier in enumerate(PRIORITY_TIER_VALUES)},
                    value=Job.priority,
                    else_=len(PRIORITY_TIER_VALUES),
                )
                priority_direction = (
                    priority_rank.asc() if order == "asc" else priority_rank.desc()
                )
                stmt = stmt.order_by(
                    recognized_priority.asc(),
                    priority_direction,
                    self._confidence_score_expression().desc().nullslast(),
                    Job.evaluated_at.desc().nullslast(),
                    Job.id.asc(),
                )
            else:
                sort_column = self._resolve_sort_column(sort_by)
                if sort_column is not None:
                    sort_direction = (
                        sort_column.asc().nullslast()
                        if order == "asc"
                        else sort_column.desc().nullslast()
                    )
                    title_direction = Job.title.asc() if order == "asc" else Job.title.desc()
                    stmt = stmt.order_by(sort_direction, title_direction, Job.id.asc())
                else:
                    stmt = stmt.order_by(*self._default_priority_order())

            start = (page - 1) * limit
            stmt = stmt.offset(start).limit(limit)
            items = list(self.session.execute(stmt).scalars().all())
            if return_details:
                return {"items": items, "total": total}
            return items
        except SQLAlchemyError as exc:
            raise RepositoryError(f"Failed to get jobs by filters: {exc}") from exc

    def _resolve_sort_column(self, sort_by: Optional[str]):
        """Resolve a normalized sort field to the appropriate SQLAlchemy column."""
        if sort_by is None:
            return None
        if sort_by == "posted_date":
            return Job.posted_at
        if sort_by == "first_seen_at":
            return Job.first_seen_at
        if sort_by == "evaluated_at":
            return Job.evaluated_at
        if sort_by == "priority_tier":
            return Job.priority
        if sort_by == "overall_decision":
            return Job.overall_decision
        if sort_by == "company":
            return Job.company
        if sort_by == "created_at":
            return Job.created_at
        return None

    def _confidence_score_expression(self):
        """Return the persisted evaluation confidence JSON expression."""
        return Job.evaluation_json["confidence_score"].as_float()

    def _default_priority_order(self) -> tuple[Any, ...]:
        """Return canonical high-to-low priority ordering expressions."""
        recognized_priority = case(
            (Job.priority.in_(PRIORITY_TIER_VALUES), 0),
            else_=1,
        )
        priority_rank = case(
            {tier: rank for rank, tier in enumerate(PRIORITY_TIER_VALUES)},
            value=Job.priority,
            else_=len(PRIORITY_TIER_VALUES),
        )
        return (
            recognized_priority.asc(),
            priority_rank.asc(),
            self._confidence_score_expression().desc().nullslast(),
            Job.evaluated_at.desc().nullslast(),
            Job.id.asc(),
        )

    def list_new(self) -> List[Job]:
        """List all jobs with status NEW."""
        try:
            stmt = select(Job).where(Job.status == JobStatus.NEW)
            return list(self.session.execute(stmt).scalars().all())
        except SQLAlchemyError as exc:
            raise RepositoryError(f"Failed to list new jobs: {exc}") from exc

    def get_dashboard_stats(self) -> dict[str, int]:
        """Compute dashboard aggregation metrics from stored jobs."""
        try:
            today = datetime.utcnow().date()
            week_start = today - timedelta(days=today.weekday())
            today_start = datetime.combine(today, datetime.min.time())
            week_start_dt = datetime.combine(week_start, datetime.min.time())

            stmt = select(
                func.count(Job.id).label("total_jobs"),
                func.coalesce(func.sum(case((Job.status == JobStatus.NEW, 1), else_=0)), 0).label("new_jobs"),
                func.coalesce(func.sum(case((Job.status == JobStatus.ACTIVE, 1), else_=0)), 0).label("active_jobs"),
                func.coalesce(func.sum(case((Job.status == JobStatus.APPLIED, 1), else_=0)), 0).label("applied_jobs"),
                func.coalesce(func.sum(case((Job.status == JobStatus.ARCHIVED, 1), else_=0)), 0).label("archived_jobs"),
                func.coalesce(func.sum(case((Job.priority == "HIGH", 1), else_=0)), 0).label("high_priority"),
                func.coalesce(func.sum(case((Job.priority == "MEDIUM", 1), else_=0)), 0).label("medium_priority"),
                func.coalesce(func.sum(case((Job.priority == "LOW", 1), else_=0)), 0).label("low_priority"),
                func.coalesce(func.sum(case((Job.overall_decision == "APPLY", 1), else_=0)), 0).label("apply_count"),
                func.coalesce(func.sum(case((Job.overall_decision == "CONSIDER", 1), else_=0)), 0).label("consider_count"),
                func.coalesce(func.sum(case((Job.overall_decision == "PASS", 1), else_=0)), 0).label("pass_count"),
                func.coalesce(func.sum(case((Job.created_at >= today_start, 1), else_=0)), 0).label("jobs_today"),
                func.coalesce(func.sum(case((Job.created_at >= week_start_dt, 1), else_=0)), 0).label("jobs_this_week"),
            )
            result = self.session.execute(stmt).one()
            return {
                "total_jobs": int(result.total_jobs or 0),
                "new_jobs": int(result.new_jobs or 0),
                "active_jobs": int(result.active_jobs or 0),
                "applied_jobs": int(result.applied_jobs or 0),
                "archived_jobs": int(result.archived_jobs or 0),
                "high_priority": int(result.high_priority or 0),
                "medium_priority": int(result.medium_priority or 0),
                "low_priority": int(result.low_priority or 0),
                "apply_count": int(result.apply_count or 0),
                "consider_count": int(result.consider_count or 0),
                "pass_count": int(result.pass_count or 0),
                "jobs_today": int(result.jobs_today or 0),
                "jobs_this_week": int(result.jobs_this_week or 0),
            }
        except SQLAlchemyError as exc:
            raise RepositoryError(f"Failed to get dashboard statistics: {exc}") from exc

    def update_status(self, job_id: uuid.UUID, status: str | JobStatus) -> Optional[Job]:
        """Update a job to a supported lifecycle status and preserve other metadata."""
        try:
            job = self.get_by_id(job_id)
            if not job:
                return None

            normalized_status = self._normalize_status(status)
            job.status = normalized_status

            if normalized_status == JobStatus.APPLIED:
                job.applied_at = datetime.utcnow()
                job.archived_at = None
            elif normalized_status == JobStatus.ARCHIVED:
                job.archived_at = datetime.utcnow()
                job.applied_at = job.applied_at or None

            return self.update(job)
        except SQLAlchemyError as exc:
            raise RepositoryError(f"Failed to update job status: {exc}") from exc

    def _normalize_status(self, status: str | JobStatus) -> JobStatus:
        """Map API-facing status names to repository enum values."""
        if isinstance(status, JobStatus):
            return status

        normalized = str(status).strip().upper()
        if normalized == "DISMISSED":
            return JobStatus.ARCHIVED
        try:
            return JobStatus(normalized)
        except ValueError as exc:
            raise ValueError(f"Invalid status: {status}") from exc

    def mark_applied(self, job_id: uuid.UUID) -> Optional[Job]:
        """Mark a job as APPLIED and set timestamp."""
        return self.update_status(job_id, JobStatus.APPLIED)

    def archive_job(self, job_id: uuid.UUID) -> Optional[Job]:
        """Archive a job manually."""
        return self.update_status(job_id, JobStatus.ARCHIVED)

    def archive_expired_jobs(self) -> int:
        """Automatically archive ACTIVE jobs older than 7 days."""
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=7)
            stmt = select(Job).where(
                (Job.status == JobStatus.ACTIVE) &
                (Job.first_seen_at < cutoff_date)
            )
            expired_jobs = self.session.execute(stmt).scalars().all()
            
            count = 0
            for job in expired_jobs:
                job.status = JobStatus.ARCHIVED
                job.archived_at = datetime.utcnow()
                count += 1
                
            if count > 0:
                self.session.commit()
                logger.info(f"repository save: archived {count} expired jobs")
            return count
        except SQLAlchemyError as exc:
            self.session.rollback()
            raise RepositoryError(f"Failed to archive expired jobs: {exc}") from exc

    def mark_ignored(self, job_id: uuid.UUID) -> Optional[Job]:
        """Mark a job as IGNORED."""
        job = self.get_by_id(job_id)
        if job:
            job.status = JobStatus.IGNORED
            return self.update(job)
        return None

    def mark_expired(self, job_id: uuid.UUID) -> Optional[Job]:
        """Mark a job as EXPIRED."""
        job = self.get_by_id(job_id)
        if job:
            job.status = JobStatus.EXPIRED
            return self.update(job)
        return None

    def delete(self, job_id: uuid.UUID) -> bool:
        """Delete a job by ID."""
        try:
            job = self.get_by_id(job_id)
            if job:
                self.session.delete(job)
                self.session.commit()
                logger.info(f"repository save: job deleted (id={job_id})")
                return True
            return False
        except SQLAlchemyError as exc:
            self.session.rollback()
            raise RepositoryError(f"Failed to delete job: {exc}") from exc

    def exists(self, job: Job) -> bool:
        """Check if a job already exists based on its canonical URL or provider ID."""
        try:
            stmt = select(Job.id).where(
                (Job.canonical_url == job.canonical_url) |
                ((Job.provider == job.provider) & (Job.provider_job_id == job.provider_job_id))
            )
            return self.session.execute(stmt).first() is not None
        except SQLAlchemyError as exc:
            raise RepositoryError(f"Failed to check if job exists: {exc}") from exc

    def update_evaluation(
        self,
        identifier: Any,
        report: Any,
        *,
        canonical_url: Optional[str] = None,
        job_id: Optional[uuid.UUID] = None,
        provider: Optional[str] = None,
        provider_job_id: Optional[str] = None,
    ) -> Optional[Job]:
        """
        Persist evaluation results into an existing Job using its canonical URL or other repository identifiers.
        Changes status to ACTIVE.
        """
        try:
            job: Optional[Job] = None

            if job_id is not None:
                job = self.get_by_id(job_id)
            elif isinstance(identifier, uuid.UUID):
                job = self.get_by_id(identifier)
            elif canonical_url is not None:
                job = self.find_by_canonical_url(canonical_url)
            elif provider is not None and provider_job_id is not None:
                job = self.find_by_provider_id(provider, provider_job_id)
            elif isinstance(identifier, str):
                job = self.find_by_canonical_url(identifier)
            else:
                raise RepositoryError("No job identifier provided for evaluation persistence")

            if not job:
                lookup_value = job_id or canonical_url or identifier
                if isinstance(lookup_value, str) and lookup_value.startswith("https://"):
                    raise RepositoryError(f"Job not found for canonical URL: {lookup_value}")
                raise RepositoryError(f"Job not found for identifier: {lookup_value}")

            job.overall_decision = report.overall_decision
            priority_tier = getattr(getattr(report, "priority", None), "priority_tier", None)
            if priority_tier is not None and hasattr(priority_tier, "value"):
                job.priority = priority_tier.value
            else:
                job.priority = priority_tier
            job.eligibility_result = report.eligibility.model_dump(mode="json") if getattr(report, "eligibility", None) else None
            job.fit_result = report.fit.model_dump(mode="json") if getattr(report, "fit", None) else None
            job.evaluation_json = report.model_dump(mode="json")
            job.evaluated_at = report.evaluated_at
            job.status = JobStatus.ACTIVE

            self.session.commit()
            self.session.refresh(job)
            logger.info(f"repository save: evaluation persisted (id={job.id})")
            return job
        except SQLAlchemyError as exc:
            self.session.rollback()
            raise RepositoryError(f"Failed to persist evaluation: {exc}") from exc
