"""Tests for Fit Agent retrieval integration."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.agents.fit import FitAgent, FitAgentError, evaluate
from app.models.candidate import CandidateProfile
from app.models.evaluation import EligibilityResult
from app.models.job import JobPosting, ATSSourceInfo, ATSSourcePlatform
from app.services.job_retriever import JobRetrieverService


@pytest.fixture
def sample_candidate():
    return CandidateProfile(
        candidate_id="cand-1",
        personal_info={
            "full_name": "Ava Example",
            "email": "ava@example.com",
            "phone": None,
            "location": "Remote",
        },
        education=[],
        work_history=[],
        projects=[],
        skills=[],
        certifications=[],
        target_job_titles=["Data Scientist"],
        target_locations=["Remote"],
    )


@pytest.fixture
def sample_job():
    return JobPosting(
        job_id="job-1",
        title="Data Scientist",
        company_name="AI Labs",
        department=None,
        location="Remote",
        workplace_type=None,
        employment_type=None,
        salary_range=None,
        raw_description="Summary: Build ML systems. Responsibilities: Ship models.",
        clean_description="Summary: Build ML systems. Responsibilities: Ship models.",
        source_info=ATSSourceInfo(
            platform=ATSSourcePlatform.NAUKRI,
            external_job_id="job-1",
            original_url="https://example.com/job-1",
        ),
    )


@pytest.mark.asyncio
async def test_fit_agent_stub():
    agent = FitAgent()
    res = await agent.evaluate_fit(
        candidate_context="Senior Backend Developer with Python experience",
        job_description="Seeking Python Engineer for LLM applications",
    )
    assert res["fit_score"] > 0
    assert len(res["strengths"]) > 0


def test_fit_agent_uses_job_retriever_context(sample_candidate, sample_job):
    retrieved_context = [
        {"score": 0.93, "payload": {"text": "Build ML systems.", "section": "summary"}},
    ]
    vector_store = MagicMock()
    vector_store.search.return_value = [
        SimpleNamespace(
            score=0.93,
            payload={"text": "Build ML systems.", "section": "summary"},
        )
    ]
    embedding_pipeline = MagicMock()
    embedding_pipeline.generate_embeddings.return_value = [[0.1, 0.2]]
    retriever = JobRetrieverService(
        embedding_pipeline=embedding_pipeline,
        vector_store=vector_store,
    )
    llm = MagicMock()
    llm.generate.return_value = {
        "technical_alignment": {"dimension_name": "Technical Alignment", "qualitative_assessment": "Strong match", "supporting_evidence": ["Strong backend work"]},
        "experience_alignment": {"dimension_name": "Experience Alignment", "qualitative_assessment": "Matches role", "supporting_evidence": ["Relevant years"]},
        "project_relevance": {"dimension_name": "Project Relevance", "qualitative_assessment": "Relevant projects", "supporting_evidence": ["Built models"]},
        "domain_familiarity": {"dimension_name": "Domain Familiarity", "qualitative_assessment": "Familiar domain", "supporting_evidence": ["ML systems"]},
        "transferable_strengths": ["Backend ML systems"],
        "identified_gaps": [],
        "supporting_evidence": ["Relevant evidence"],
        "reasoning_summary": "Strong fit.",
    }

    eligibility = EligibilityResult(
        is_eligible=True,
        pass_rate=1.0,
        evaluated_constraints=[],
        failed_constraints=[],
        reasoning_summary="Eligible.",
    )

    with patch("app.agents.fit.get_llm_provider", return_value=llm):
        result = evaluate(
            sample_candidate,
            sample_job,
            eligibility,
            persisted_job_id="persisted-uuid",
            retriever=retriever,
        )

    assert result.reasoning_summary == "Strong fit."
    vector_store.search.assert_called_once()
    search_kwargs = vector_store.search.call_args.kwargs
    assert search_kwargs["query_vector"] == [0.1, 0.2]
    assert search_kwargs["query_filter"].must[0].key == "job_id"
    assert search_kwargs["query_filter"].must[0].match.value == "persisted-uuid"
    assert "vector" not in search_kwargs
    assert "filter" not in search_kwargs
    assert sample_job.job_id == "job-1"
    prompt_payload = json.loads(llm.generate.call_args.kwargs["user_prompt"])
    assert "retrieved_job_context" in prompt_payload
    assert prompt_payload["retrieved_job_context"] == retrieved_context
    assert "raw_description" not in json.dumps(prompt_payload["job_posting"])


def test_fit_requires_persisted_job_id_for_eligible_retrieval(sample_candidate, sample_job):
    eligibility = EligibilityResult(
        is_eligible=True,
        pass_rate=1.0,
        reasoning_summary="Eligible.",
    )

    with pytest.raises(FitAgentError, match="persisted_job_id is required"):
        evaluate(sample_candidate, sample_job, eligibility)


def test_fit_requires_injected_retriever_for_eligible_retrieval(
    sample_candidate,
    sample_job,
):
    eligibility = EligibilityResult(
        is_eligible=True,
        pass_rate=1.0,
        reasoning_summary="Eligible.",
    )

    with pytest.raises(FitAgentError, match="injected JobRetrieverService"):
        evaluate(
            sample_candidate,
            sample_job,
            eligibility,
            persisted_job_id="persisted-uuid",
        )


def test_ineligible_fit_shortcut_does_not_require_persisted_job_id(
    sample_candidate,
    sample_job,
):
    eligibility = EligibilityResult(
        is_eligible=False,
        pass_rate=0.0,
        reasoning_summary="Ineligible.",
    )

    result = evaluate(sample_candidate, sample_job, eligibility)

    assert result.supporting_evidence == ["Skipped due to ineligibility."]
