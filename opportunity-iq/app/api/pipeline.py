"""API routes for manually triggering the shared pipeline scheduler."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.services.scheduler import PipelineRunSummary, ScheduledIngestionScheduler

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/pipeline", tags=["Pipeline"])


def get_pipeline_scheduler(request: Request) -> ScheduledIngestionScheduler:
    """Return the application-scoped scheduler used by manual and timed runs."""
    scheduler = getattr(request.app.state, "scheduler", None)
    if scheduler is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Pipeline scheduler is unavailable",
        )
    return scheduler


PipelineScheduler = Annotated[
    ScheduledIngestionScheduler,
    Depends(get_pipeline_scheduler),
]


@router.post("/run", response_model=PipelineRunSummary)
async def run_pipeline(scheduler: PipelineScheduler) -> PipelineRunSummary:
    """Execute exactly one run through the shared scheduler orchestration."""
    if scheduler.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Pipeline run already in progress",
        )

    completed = await scheduler.run_once()
    if not completed:
        if scheduler.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Pipeline run already in progress",
            )
        logger.error("manual pipeline run failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Pipeline run failed",
        )

    summary = scheduler.last_run_summary
    if summary is None or summary.status != "completed":
        logger.error("manual pipeline run completed without a valid summary")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Pipeline run failed",
        )
    return summary


@router.get("/status")
def get_pipeline_status(scheduler: PipelineScheduler) -> dict[str, bool]:
    """Expose the shared scheduler's current one-shot execution state."""
    return {"is_running": scheduler.is_active}
