"""
Evaluation Pipeline Orchestration Service for Opportunity IQ.

Coordinates the multi-agent AI evaluation reasoning pipeline for candidate profiles
against normalized job postings.

Orchestrates:
1. Eligibility Agent
2. Fit Agent
3. Priority Agent
"""

import logging
import time
import uuid
from datetime import datetime
from typing import List, Optional, Any

from app.agents.eligibility import evaluate as evaluate_eligibility
from app.agents.fit import evaluate as evaluate_fit
from app.agents.priority import evaluate as evaluate_priority
from app.models.candidate import CandidateProfile
from app.models.evaluation import (
    AgentExecutionMeta,
    EligibilityResult,
    EvaluationReport,
    FitResult,
    PriorityResult,
)
from app.models.job import JobPosting
from app.repositories.job_repository import RepositoryError
from app.services.job_retriever import JobRetrieverService

logger = logging.getLogger(__name__)


class EvaluationPipelineError(Exception):
    """Raised when an error occurs within the evaluation pipeline orchestration."""
    pass


class AgentExecutionError(EvaluationPipelineError):
    """Raised when an underlying AI agent execution fails."""
    pass


class ReportConstructionError(EvaluationPipelineError):
    """Raised when the EvaluationReport construction fails."""
    pass


def evaluate_job(
    candidate: CandidateProfile,
    job: JobPosting,
    persisted_job_id: uuid.UUID | str | None = None,
    job_retriever: JobRetrieverService | None = None,
    repository: Optional[Any] = None,
) -> EvaluationReport:
    """
    Orchestrate the AI reasoning evaluation pipeline for a candidate against a job posting.
    """
    start_time = time.perf_counter()

    candidate_id = getattr(candidate, "candidate_id", None) or "unknown_candidate"
    job_id = getattr(job, "job_id", None) or "unknown_job"

    logger.info("evaluation started")

    # Step 1: Execute Eligibility Agent
    try:
        eligibility_result: EligibilityResult = evaluate_eligibility(
            candidate=candidate,
            job=job,
        )
        logger.info("eligibility completed")
    except Exception as exc:
        raise AgentExecutionError(f"Eligibility agent failed: {exc}") from exc

    supporting_evidence: List[str] = []
    
    # Consolidate eligibility evidence
    if eligibility_result.reasoning_summary:
        supporting_evidence.append(eligibility_result.reasoning_summary)
    for constraint in eligibility_result.failed_constraints:
        if constraint.notes:
            supporting_evidence.append(
                f"Failed Constraint ({constraint.criterion_name}): {constraint.notes}"
            )

    # Step 2: Execute Fit Agent
    try:
        fit_result: FitResult = evaluate_fit(
            candidate=candidate,
            job=job,
            eligibility=eligibility_result,
            persisted_job_id=persisted_job_id,
            retriever=job_retriever,
        )
        logger.info("fit completed")
    except Exception as exc:
        raise AgentExecutionError(f"Fit agent failed: {exc}") from exc

    if fit_result.reasoning_summary:
        supporting_evidence.append(f"Fit Summary: {fit_result.reasoning_summary}")
    if fit_result.supporting_evidence:
        supporting_evidence.extend(fit_result.supporting_evidence)

    # Step 3: Execute Priority Agent
    try:
        priority_result: PriorityResult = evaluate_priority(
            candidate=candidate,
            job=job,
            eligibility=eligibility_result,
            fit=fit_result,
        )
        logger.info("priority completed")
    except Exception as exc:
        raise AgentExecutionError(f"Priority agent failed: {exc}") from exc

    # Use PriorityAgent output to drive final decision
    if priority_result.priority_tier.upper() == "SKIP":
        overall_decision = "PASS"
    elif priority_result.priority_tier.upper() in ["P0", "P1"]:
        overall_decision = "APPLY"
    else:
        overall_decision = "CONSIDER"
        
    confidence_score = priority_result.confidence_score
    
    if priority_result.reasoning:
        supporting_evidence.append(f"Priority Reasoning: {priority_result.reasoning}")

    # Execution telemetry metadata
    execution_time_ms = round((time.perf_counter() - start_time) * 1000, 2)
    execution_meta = AgentExecutionMeta(
        agent_version="1.0.0",
        execution_time_ms=execution_time_ms,
        llm_model_used="gemini-2.5-flash",
        total_tokens_used=None,
        cached_response=False,
    )

    # Step 4: Construct EvaluationReport
    evaluation_id = f"eval_{uuid.uuid4().hex[:12]}"

    try:
        report = EvaluationReport(
            evaluation_id=evaluation_id,
            candidate_id=candidate_id,
            job_id=job_id,
            evaluated_at=datetime.utcnow(),
            overall_decision=overall_decision,
            confidence_score=confidence_score,
            eligibility=eligibility_result,
            fit=fit_result,
            priority=priority_result,
            supporting_evidence=supporting_evidence,
            execution_metadata=execution_meta,
        )
        logger.info("report created")
    except Exception as exc:
        raise ReportConstructionError(f"Failed to create evaluation report model: {exc}") from exc

    if repository:
        canonical_url = None
        if job.source_info and job.source_info.original_url:
            canonical_url = str(job.source_info.original_url)
        elif job.application_url:
            canonical_url = str(job.application_url)
        else:
            canonical_url = f"urn:uuid:{job.job_id}"

        try:
            repository.update_evaluation(canonical_url, report)
        except Exception as exc:
            raise RepositoryError(f"Failed to persist evaluation report: {exc}") from exc

        logger.info("evaluation persisted")

    logger.info("evaluation finished")

    return report


class EvaluationPipeline:
    """
    Class-based orchestration manager for OpportunityIQ's AI evaluation pipeline.
    """

    def __init__(
        self,
        repository: Optional[Any] = None,
        job_retriever: JobRetrieverService | None = None,
    ) -> None:
        self.repository = repository
        self.job_retriever = job_retriever

    def evaluate_job(
        self,
        candidate: CandidateProfile,
        job: JobPosting,
        persisted_job_id: uuid.UUID | str | None = None,
    ) -> EvaluationReport:
        """
        Execute candidate evaluation pipeline.
        """
        return evaluate_job(
            candidate=candidate,
            job=job,
            persisted_job_id=persisted_job_id,
            job_retriever=self.job_retriever,
            repository=self.repository,
        )

    async def evaluate_job_async(
        self,
        candidate: CandidateProfile,
        job: JobPosting,
        persisted_job_id: uuid.UUID | str | None = None,
    ) -> EvaluationReport:
        """
        Async execution wrapper for candidate evaluation pipeline.
        """
        return evaluate_job(
            candidate=candidate,
            job=job,
            persisted_job_id=persisted_job_id,
            job_retriever=self.job_retriever,
            repository=self.repository,
        )
