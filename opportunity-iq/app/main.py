"""
FastAPI Entrypoint for Opportunity IQ Application.
Registers routes, middleware, database initialization, and status healthchecks.
"""

import logging
import os
from pathlib import Path
import tempfile
from typing import Any, Callable

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.dashboard import router as dashboard_router
from app.api.jobs import router as jobs_router
from app.api.pipeline import router as pipeline_router
from app.config import settings, validate_startup_config
from app.db.session import get_session
from app.models.candidate import CandidateProfile
from app.repositories.candidate_repository import CandidateRepository
from app.repositories.job_repository import JobRepository
from app.services.evaluation_pipeline import EvaluationPipeline
from app.services.job_retriever import JobRetrieverService
from app.ingestion.base import (
    JobProviderError,
    ProviderConnectionError,
    ProviderParsingError,
)
from app.ingestion.browser import BrowserManagerError
from app.ingestion.naukri import NaukriProvider
from app.services.job_normalizer import (
    JobNormalizationError,
    MalformedJobPayloadError,
    UnsupportedProviderError,
)
from app.services.job_pipeline import process_jobs
from app.services.job_validator import (
    EmptyJobPostingError,
    InvalidJobPostingError,
    JobValidationError,
)
from app.services.profile_validator import (
    EmptyCandidateProfileError,
    InvalidCandidateProfileError,
    ProfileValidationError,
)
from app.services.resume_extractor import (
    EmptyResumeTextError,
    InvalidResponseFormatError,
    LLMProviderError,
    PromptNotFoundError,
    ResumeExtractionError,
)
from app.services.resume_pipeline import process_resume
from app.services.resume_reader import (
    EmptyResumeError,
    InvalidPDFError,
    ResumeReaderError,
)
from app.services.scheduler import ScheduledIngestionScheduler, create_qdrant_client

logger = logging.getLogger(__name__)

scheduler = None


def _create_evaluation_pipeline(vector_store: Any | None = None) -> EvaluationPipeline:
    class JobEvaluationRepository:
        def update_evaluation(self, identifier: Any, report: Any, **kwargs: Any):
            with get_session() as session:
                return JobRepository(session).update_evaluation(identifier, report, **kwargs)

    configured_vector_store = (
        vector_store if vector_store is not None else create_qdrant_client()
    )
    return EvaluationPipeline(
        repository=JobEvaluationRepository(),
        job_retriever=JobRetrieverService(vector_store=configured_vector_store),
    )


def _build_candidate_factory() -> Callable[[], CandidateProfile | None]:
    def candidate_factory() -> CandidateProfile | None:
        with get_session() as session:
            repository = CandidateRepository(session)
            latest_candidate = repository.get_latest()
            if latest_candidate is None:
                return None
            return repository.to_candidate_profile(latest_candidate)

    return candidate_factory


app = FastAPI(
    title=settings.APP_NAME,
    description="Personal multi-agent job application assistant API",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.include_router(dashboard_router)
app.include_router(pipeline_router)

@app.on_event("startup")
async def startup_event() -> None:
    """Validate critical configuration values before serving requests."""
    logger.info("Application startup initiated.")
    validate_startup_config(settings)
    logger.info("Application startup configuration validated.")

    global scheduler
    qdrant_client = create_qdrant_client()
    run_times = [
        scheduled_time.strip()
        for scheduled_time in settings.SCHEDULER_RUN_TIMES.split(",")
        if scheduled_time.strip()
    ]
    scheduler = ScheduledIngestionScheduler(
        provider_factory=lambda: NaukriProvider(),
        run_times=run_times,
        enabled=settings.SCHEDULER_ENABLED,
        evaluation_pipeline=_create_evaluation_pipeline(
            vector_store=qdrant_client,
        ),
        candidate_factory=_build_candidate_factory(),
        vector_store=qdrant_client,
        provider_name="naukri",
    )
    app.state.scheduler = scheduler
    if settings.SCHEDULER_ENABLED:
        await scheduler.start()
        logger.info("scheduler started")


@app.on_event("shutdown")
async def shutdown_event() -> None:
    """Stop the background scheduler on shutdown."""
    global scheduler
    if scheduler is not None:
        await scheduler.stop()
    app.state.scheduler = None


# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["System"])
async def health_check():
    """Healthcheck endpoint verifying FastAPI backend availability."""
    return {
        "status": "online",
        "app_name": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "version": "0.1.0",
    }


@app.get("/", tags=["System"])
async def root():
    """Root endpoint welcoming user to Opportunity IQ."""
    return {
        "message": f"Welcome to {settings.APP_NAME} API.",
        "docs": "/docs",
        "status": "ready_for_scaffold_extension",
    }


@app.post(
    "/candidate/upload-resume",
    tags=["Candidate"],
    summary="Upload and process a candidate resume",
    description="Uploads a resume PDF, executes the complete resume ingestion pipeline, and returns a validated CandidateProfile.",
)
async def upload_resume(resume: UploadFile = File(...)):
    """
    Upload a resume PDF file and process it through the ingestion pipeline.
    """
    logger.info("Upload received: filename=%s", resume.filename if resume else None)

    if not resume or not resume.filename:
        logger.warning("Upload failed: Missing file or filename.")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "status": "error",
                "message": "Missing file upload.",
                "detail": "No resume file was uploaded or filename is missing.",
            },
        )

    filename = resume.filename
    if not filename.lower().endswith(".pdf"):
        logger.warning("Upload failed: Invalid file extension for '%s'.", filename)
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "status": "error",
                "message": "Invalid file extension.",
                "detail": "Only PDF documents (.pdf) are supported.",
            },
        )

    content = await resume.read()
    if not content or len(content.strip()) == 0:
        logger.warning("Upload failed: Empty upload for '%s'.", filename)
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "status": "error",
                "message": "Empty upload.",
                "detail": "The uploaded file contains no data.",
            },
        )

    temp_file_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as temp_file:
            temp_file.write(content)
            temp_file_path = Path(temp_file.name)

        logger.info("Temporary file created at: %s", temp_file_path)

        logger.info("Pipeline started for file: %s", filename)
        candidate = process_resume(temp_file_path)
        logger.info("Pipeline completed for file: %s", filename)

        with get_session() as session:
            candidate_repo = CandidateRepository(session)
            candidate_repo.save(candidate)

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "success",
                "message": "Resume processed successfully.",
                "candidate": candidate.model_dump(mode="json"),
            },
        )

    except (InvalidPDFError, EmptyResumeError, EmptyResumeTextError) as exc:
        logger.warning("Upload failed due to invalid PDF content for '%s': %s", filename, exc)
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "status": "error",
                "message": "Invalid or empty resume file content.",
                "detail": str(exc),
            },
        )

    except (
        ProfileValidationError,
        InvalidCandidateProfileError,
        EmptyCandidateProfileError,
    ) as exc:
        logger.error("Validation error for '%s': %s", filename, exc)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "status": "error",
                "message": "Candidate profile validation failed.",
                "detail": str(exc),
            },
        )

    except (
        ResumeReaderError,
        ResumeExtractionError,
        LLMProviderError,
        PromptNotFoundError,
        InvalidResponseFormatError,
    ) as exc:
        logger.error("Pipeline failure for '%s': %s", filename, exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "status": "error",
                "message": "An error occurred during resume processing.",
                "detail": str(exc),
            },
        )

    except Exception as exc:
        logger.error("Unexpected error for '%s': %s", filename, exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "status": "error",
                "message": "An unexpected internal error occurred.",
                "detail": "An internal server error occurred while processing the request.",
            },
        )

    finally:
        if temp_file_path and temp_file_path.exists():
            try:
                os.remove(temp_file_path)
                logger.info("Temporary file deleted: %s", temp_file_path)
            except Exception as cleanup_exc:
                logger.error("Failed to delete temporary file '%s': %s", temp_file_path, cleanup_exc)


@app.get(
    "/candidate/current",
    tags=["Candidate"],
    summary="Get the current candidate profile used for matching",
)
def get_current_candidate() -> dict[str, Any]:
    """Return the latest persisted candidate selected by the evaluation path."""
    with get_session() as session:
        repository = CandidateRepository(session)
        latest_candidate = repository.get_latest()
        if latest_candidate is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No candidate profile is currently used for matching.",
            )
        candidate = repository.to_candidate_profile(latest_candidate)
        return {
            "candidate": candidate.model_dump(mode="json"),
            "last_updated": latest_candidate.updated_at.isoformat(),
        }


def get_naukri_provider() -> NaukriProvider:
    """Dependency provider returning an initialized NaukriProvider instance."""
    return NaukriProvider()


@app.get(
    "/jobs/naukri",
    tags=["Jobs"],
    summary="Ingest and process jobs from Naukri",
    description="Fetches raw job postings from Naukri, normalizes them, validates them against the JobPosting domain model, and returns processed jobs.",
)
async def fetch_naukri_jobs(
    provider: NaukriProvider = Depends(get_naukri_provider),
):
    """
    Fetch and process job postings from Naukri.com via the job ingestion pipeline.
    """
    logger.info("Request received for /jobs/naukri endpoint.")
    logger.info("NaukriProvider initialized successfully.")

    try:
        jobs = await process_jobs(provider)
        serialized_jobs = [job.model_dump(mode="json") for job in jobs]
        logger.info(
            "Job pipeline completed for Naukri. Returned %d job(s).",
            len(serialized_jobs),
        )

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "success",
                "provider": "naukri",
                "count": len(serialized_jobs),
                "jobs": serialized_jobs,
            },
        )
    except (
        UnsupportedProviderError,
        MalformedJobPayloadError,
        EmptyJobPostingError,
    ) as exc:
        logger.warning(
            "Invalid provider or job payload configuration for Naukri: %s", exc
        )
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "status": "error",
                "message": "Invalid provider or payload configuration.",
                "detail": str(exc),
            },
        )
    except (
        ProviderConnectionError,
        ProviderParsingError,
        JobProviderError,
        BrowserManagerError,
        JobNormalizationError,
        InvalidJobPostingError,
        JobValidationError,
    ) as exc:
        logger.error("Naukri job pipeline failure: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "status": "error",
                "message": "Failed to fetch or process jobs from Naukri.",
                "detail": "An error occurred during Naukri job retrieval or processing.",
            },
        )
    except Exception as exc:
        logger.error("Unexpected error in /jobs/naukri endpoint: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "status": "error",
                "message": "An unexpected error occurred during job processing.",
                "detail": "An internal server error occurred while processing the request.",
            },
        )


app.include_router(jobs_router)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
    )
