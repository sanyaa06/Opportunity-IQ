"""
Tests for Priority Agent behavior.
"""

import pytest
from app.agents.priority import PriorityAgent
from app.models.evaluation import PriorityResult, PriorityTier


class DummyModel:
    def __init__(self, payload):
        self.payload = payload
        for k, v in payload.items():
            setattr(self, k, v)

    def model_dump(self, mode="json"):
        return self.payload


class FakeLLMProvider:
    def generate(self, system_prompt, user_prompt, temperature=None, response_schema=None):
        return {
            "priority_tier": "P1",
            "reasoning": "Strong match with a few manageable gaps.",
            "decision_factors": ["Eligible", "Strong technical alignment"],
            "tradeoffs": ["Limited cloud experience"],
            "confidence_score": 0.86,
        }


@pytest.mark.asyncio
async def test_priority_agent_stub():
    agent = PriorityAgent()
    res = await agent.calculate_priority(
        eligibility_result={"is_eligible": True},
        fit_result={"fit_score": 85},
        job_meta={"title": "AI Engineer"},
    )
    assert "priority_tier" in res
    assert res["composite_score"] > 0


@pytest.mark.asyncio
async def test_priority_agent_evaluate_priority_wrapper(monkeypatch):
    monkeypatch.setattr(
        "app.agents.priority.get_llm_provider",
        lambda: FakeLLMProvider(),
    )

    agent = PriorityAgent()
    result = await agent.evaluate_priority(
        candidate=DummyModel({"candidate_id": "candidate-1"}),
        job=DummyModel({"job_id": "job-1"}),
        eligibility=DummyModel({"is_eligible": True, "pass_rate": 1.0, "reasoning_summary": "Meets requirements"}),
        fit=DummyModel({"reasoning_summary": "Strong fit"}),
    )

    assert isinstance(result, PriorityResult)
    assert result.priority_tier == PriorityTier.P1
    assert result.confidence_score > 0
