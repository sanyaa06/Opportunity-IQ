import pytest
from unittest.mock import patch, MagicMock

from app.services.evaluation_pipeline import (
    evaluate_job,
    EvaluationPipeline,
    AgentExecutionError,
    ReportConstructionError,
)
from app.models.evaluation import (
    EligibilityResult,
    FitResult,
    PriorityResult,
    PriorityTier,
)
from app.models.candidate import CandidateProfile
from app.models.job import JobPosting, ATSSourceInfo, ATSSourcePlatform
from app.repositories.job_repository import JobRepository, RepositoryError
from app.services.job_retriever import JobRetrieverService


@pytest.fixture
def dummy_candidate():
    # Use patch or MagicMock to simulate a valid candidate if model instantiation is complex.
    # Since we're just orchestrating, we can use a mock that has the required attributes.
    candidate = MagicMock(spec=CandidateProfile)
    candidate.candidate_id = "cand_123"
    return candidate


@pytest.fixture
def dummy_job():
    job = MagicMock(spec=JobPosting)
    job.job_id = "job_123"
    source_info = MagicMock(spec=ATSSourceInfo)
    source_info.original_url = "https://naukri.com/job_123"
    job.source_info = source_info
    job.application_url = None
    return job


@pytest.fixture
def eligibility_pass():
    return EligibilityResult(
        is_eligible=True,
        pass_rate=1.0,
        evaluated_constraints=[],
        failed_constraints=[],
        reasoning_summary="Eligible candidate."
    )


@pytest.fixture
def eligibility_fail():
    return EligibilityResult(
        is_eligible=False,
        pass_rate=0.5,
        evaluated_constraints=[],
        failed_constraints=[],
        reasoning_summary="Ineligible due to missing skills."
    )


@pytest.fixture
def dummy_fit():
    return FitResult(
        transferable_strengths=[],
        identified_gaps=[],
        supporting_evidence=["Strong Python"],
        reasoning_summary="Good technical fit."
    )


@pytest.fixture
def dummy_priority():
    return PriorityResult(
        priority_tier=PriorityTier.P1,
        reasoning="Good match.",
        decision_factors=[],
        tradeoffs=[],
        confidence_score=0.9
    )


@patch("app.services.evaluation_pipeline.logger")
@patch("app.services.evaluation_pipeline.evaluate_priority")
@patch("app.services.evaluation_pipeline.evaluate_fit")
@patch("app.services.evaluation_pipeline.evaluate_eligibility")
def test_successful_evaluation(mock_eligibility, mock_fit, mock_priority, mock_logger, dummy_candidate, dummy_job, eligibility_pass, dummy_fit, dummy_priority):
    mock_eligibility.return_value = eligibility_pass
    mock_fit.return_value = dummy_fit
    mock_priority.return_value = dummy_priority
    
    mock_repo = MagicMock(spec=JobRepository)

    mock_retriever = MagicMock(spec=JobRetrieverService)
    pipeline = EvaluationPipeline(
        repository=mock_repo,
        job_retriever=mock_retriever,
    )
    report = pipeline.evaluate_job(
        candidate=dummy_candidate,
        job=dummy_job,
        persisted_job_id="persisted-uuid",
    )

    # Verify agent calls
    mock_eligibility.assert_called_once_with(candidate=dummy_candidate, job=dummy_job)
    mock_fit.assert_called_once_with(
        candidate=dummy_candidate,
        job=dummy_job,
        eligibility=eligibility_pass,
        persisted_job_id="persisted-uuid",
        retriever=mock_retriever,
    )
    mock_priority.assert_called_once_with(
        candidate=dummy_candidate, job=dummy_job, eligibility=eligibility_pass, fit=dummy_fit
    )

    # Verify report contents
    assert report.candidate_id == "cand_123"
    assert report.job_id == "job_123"
    assert report.overall_decision == "APPLY" # P1 maps to APPLY
    assert report.confidence_score == 0.9
    assert report.eligibility == eligibility_pass
    assert report.fit == dummy_fit
    assert report.priority == dummy_priority

    # Verify persistence
    mock_repo.update_evaluation.assert_called_once_with("https://naukri.com/job_123", report)

    # Verify logging
    log_messages = [call.args[0] for call in mock_logger.info.mock_calls]
    assert "evaluation started" in log_messages
    assert "eligibility completed" in log_messages
    assert "fit completed" in log_messages
    assert "priority completed" in log_messages
    assert "report created" in log_messages
    assert "evaluation persisted" in log_messages
    assert "evaluation finished" in log_messages


@patch("app.services.evaluation_pipeline.logger")
@patch("app.services.evaluation_pipeline.evaluate_priority")
@patch("app.services.evaluation_pipeline.evaluate_fit")
@patch("app.services.evaluation_pipeline.evaluate_eligibility")
def test_ineligible_short_circuit(mock_eligibility, mock_fit, mock_priority, mock_logger, dummy_candidate, dummy_job, eligibility_fail):
    mock_eligibility.return_value = eligibility_fail
    
    # Mock the deterministic returns that the agents would normally provide
    mock_fit_res = MagicMock(spec=FitResult)
    mock_fit_res.reasoning_summary = "Candidate did not meet baseline eligibility constraints; qualitative fit evaluation skipped."
    mock_fit_res.supporting_evidence = ["Skipped due to ineligibility."]
    mock_fit.return_value = mock_fit_res
    
    mock_priority_res = MagicMock(spec=PriorityResult)
    mock_priority_res.priority_tier = "SKIP"
    mock_priority_res.confidence_score = 1.0
    mock_priority_res.reasoning = "Candidate is ineligible for this role. Do not apply."
    mock_priority.return_value = mock_priority_res

    report = evaluate_job(candidate=dummy_candidate, job=dummy_job)

    # Verify agent calls
    mock_eligibility.assert_called_once()
    mock_fit.assert_called_once_with(
        candidate=dummy_candidate,
        job=dummy_job,
        eligibility=eligibility_fail,
        persisted_job_id=None,
        retriever=None,
    )
    mock_priority.assert_called_once_with(
        candidate=dummy_candidate, job=dummy_job, eligibility=eligibility_fail, fit=mock_fit_res
    )

    # Verify report contents
    assert report.overall_decision == "PASS"
    assert report.confidence_score == 1.0
    assert report.eligibility == eligibility_fail
    assert report.fit == mock_fit_res
    assert report.priority == mock_priority_res

    # Verify logging contains all completed steps
    log_messages = [call.args[0] for call in mock_logger.info.mock_calls]
    assert "eligibility completed" in log_messages
    assert "fit completed" in log_messages
    assert "priority completed" in log_messages


@patch("app.services.evaluation_pipeline.evaluate_eligibility")
def test_eligibility_agent_failure(mock_eligibility, dummy_candidate, dummy_job):
    mock_eligibility.side_effect = ValueError("API Error")

    with pytest.raises(AgentExecutionError) as exc_info:
        evaluate_job(candidate=dummy_candidate, job=dummy_job)
    
    assert "Eligibility agent failed" in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, ValueError)


@patch("app.services.evaluation_pipeline.evaluate_fit")
@patch("app.services.evaluation_pipeline.evaluate_eligibility")
def test_fit_agent_failure(mock_eligibility, mock_fit, dummy_candidate, dummy_job, eligibility_pass):
    mock_eligibility.return_value = eligibility_pass
    mock_fit.side_effect = ValueError("Fit API Error")

    with pytest.raises(AgentExecutionError) as exc_info:
        evaluate_job(candidate=dummy_candidate, job=dummy_job)
        
    assert "Fit agent failed" in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, ValueError)


@patch("app.services.evaluation_pipeline.evaluate_priority")
@patch("app.services.evaluation_pipeline.evaluate_fit")
@patch("app.services.evaluation_pipeline.evaluate_eligibility")
def test_priority_agent_failure(mock_eligibility, mock_fit, mock_priority, dummy_candidate, dummy_job, eligibility_pass, dummy_fit):
    mock_eligibility.return_value = eligibility_pass
    mock_fit.return_value = dummy_fit
    mock_priority.side_effect = ValueError("Priority API Error")

    with pytest.raises(AgentExecutionError) as exc_info:
        evaluate_job(candidate=dummy_candidate, job=dummy_job)
        
    assert "Priority agent failed" in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, ValueError)


@patch("app.services.evaluation_pipeline.EvaluationReport")
@patch("app.services.evaluation_pipeline.evaluate_priority")
@patch("app.services.evaluation_pipeline.evaluate_fit")
@patch("app.services.evaluation_pipeline.evaluate_eligibility")
def test_report_construction_failure(mock_eligibility, mock_fit, mock_priority, mock_report_cls, dummy_candidate, dummy_job, eligibility_pass, dummy_fit, dummy_priority):
    mock_eligibility.return_value = eligibility_pass
    mock_fit.return_value = dummy_fit
    mock_priority.return_value = dummy_priority
    
    # Simulate a validation error during report construction
    mock_report_cls.side_effect = ValueError("Validation Error")

    with pytest.raises(ReportConstructionError) as exc_info:
        evaluate_job(candidate=dummy_candidate, job=dummy_job)
        
    assert "Failed to create evaluation report model" in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, ValueError)


@patch("app.services.evaluation_pipeline.evaluate_priority")
@patch("app.services.evaluation_pipeline.evaluate_fit")
@patch("app.services.evaluation_pipeline.evaluate_eligibility")
def test_persistence_failure(mock_eligibility, mock_fit, mock_priority, dummy_candidate, dummy_job, eligibility_pass, dummy_fit, dummy_priority):
    mock_eligibility.return_value = eligibility_pass
    mock_fit.return_value = dummy_fit
    mock_priority.return_value = dummy_priority
    
    mock_repo = MagicMock(spec=JobRepository)
    mock_repo.update_evaluation.side_effect = RepositoryError("DB write failed")

    with pytest.raises(RepositoryError) as exc_info:
        evaluate_job(candidate=dummy_candidate, job=dummy_job, repository=mock_repo)
        
    assert "DB write failed" in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, RepositoryError)


@patch("app.services.evaluation_pipeline.evaluate_priority")
@patch("app.services.evaluation_pipeline.evaluate_fit")
@patch("app.services.evaluation_pipeline.evaluate_eligibility")
def test_evaluation_pipeline_uses_real_job_posting_boundary(
    mock_eligibility,
    mock_fit,
    mock_priority,
    dummy_candidate,
    eligibility_pass,
    dummy_fit,
    dummy_priority,
):
    job = JobPosting(
        job_id="provider-facing-job-id",
        title="Data Engineer",
        company_name="Data Co",
        location="Remote",
        raw_description="Build data pipelines with Python.",
        requirements=[{"description": "Python", "category": "Language"}],
        source_info={
            "platform": "naukri",
            "external_job_id": "provider-facing-job-id",
            "original_url": "https://example.com/jobs/123",
        },
    )
    mock_eligibility.return_value = eligibility_pass
    mock_fit.return_value = dummy_fit
    mock_priority.return_value = dummy_priority
    mock_retriever = MagicMock(spec=JobRetrieverService)

    report = evaluate_job(
        candidate=dummy_candidate,
        job=job,
        persisted_job_id="persisted-uuid",
        job_retriever=mock_retriever,
    )

    assert report.job_id == "provider-facing-job-id"
    assert mock_eligibility.call_args.kwargs["job"] is job
    assert mock_fit.call_args.kwargs["persisted_job_id"] == "persisted-uuid"
    assert mock_fit.call_args.kwargs["retriever"] is mock_retriever
    assert job.job_id == "provider-facing-job-id"
    assert job.model_dump(mode="json")["requirements"][0]["description"] == "Python"
