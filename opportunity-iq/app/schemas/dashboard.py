"""Pydantic schemas for dashboard statistics."""

from pydantic import BaseModel, ConfigDict


class DashboardStatsResponse(BaseModel):
    """Aggregated dashboard statistics for jobs."""

    total_jobs: int
    new_jobs: int
    active_jobs: int
    applied_jobs: int
    archived_jobs: int
    high_priority: int
    medium_priority: int
    low_priority: int
    apply_count: int
    consider_count: int
    pass_count: int
    jobs_today: int
    jobs_this_week: int

    model_config = ConfigDict(from_attributes=True)
