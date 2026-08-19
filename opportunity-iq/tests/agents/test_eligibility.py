"""
Tests for Eligibility Agent stub.
"""

import json
import logging

import pytest
from pydantic import ValidationError
from unittest.mock import MagicMock, patch

from app.agents.eligibility import (
    ELIGIBILITY_TRANSPORT_SCHEMA,
    EligibilityAgent,
    InvalidAgentResponseError,
    SCHEMA_REPAIR_INSTRUCTION,
    _load_prompt,
    _normalize_constraint_formatting,
    _transport_to_domain_payload,
    evaluate,
)
from app.models.evaluation import EligibilityResult
from app.models.job import JobPosting


def _valid_transport_response() -> dict:
    constraint = {
        "criterion_name": "Minimum Experience",
        "required_value": "2 years",
        "candidate_value": "4 years",
        "passed": True,
        "severity": "info",
        "notes": "SATISFIED",
    }
    return {
        "is_eligible": True,
        "evaluated_constraints": [constraint],
        "reasoning_summary": "Eligible.",
    }


def _valid_response() -> dict:
    return _transport_to_domain_payload(_valid_transport_response())


@pytest.mark.asyncio
async def test_eligibility_agent_stub():
    agent = EligibilityAgent()
    res = await agent.evaluate_eligibility(
        candidate_data={"years_exp": 5},
        job_data={"min_exp": 3},
    )
    assert res["is_eligible"] is True
    assert "reasoning_summary" in res


@patch("app.agents.eligibility.get_llm_provider")
@patch("app.agents.eligibility._load_prompt", return_value="system prompt")
def test_eligibility_evaluates_reconstructed_job_posting_without_model_dump_error(
    mock_load_prompt,
    mock_get_llm_provider,
):
    llm = MagicMock()
    llm.generate.return_value = {
        "is_eligible": True,
        "evaluated_constraints": [],
        "reasoning_summary": "Eligible.",
    }
    mock_get_llm_provider.return_value = llm
    candidate = MagicMock(candidate_id="candidate-123")
    candidate.model_dump.return_value = {"candidate_id": "candidate-123"}
    job = JobPosting(
        job_id="provider-facing-job-id",
        title="Data Engineer",
        company_name="Data Co",
        location="Remote",
        raw_description="Build data pipelines with Python.",
        requirements=[{"description": "Python", "category": "Language"}],
        source_info={"platform": "naukri", "external_job_id": "provider-facing-job-id"},
    )

    result = evaluate(candidate, job)

    assert result.is_eligible is True
    payload = llm.generate.call_args.kwargs["user_prompt"]
    assert "provider-facing-job-id" in payload
    assert llm.generate.call_args.kwargs["response_schema"] == ELIGIBILITY_TRANSPORT_SCHEMA
    assert llm.generate.call_args.kwargs["response_schema"] != EligibilityResult.model_json_schema()
    assert llm.generate.call_args.kwargs["schema_repair_instruction"] == SCHEMA_REPAIR_INSTRUCTION


def test_eligibility_prompt_matches_transport_schema():
    prompt = _load_prompt()

    for field_name in (
        "is_eligible",
        "evaluated_constraints",
        "reasoning_summary",
    ):
        assert f'"{field_name}"' in prompt
    assert "Do not return `pass_rate` or `failed_constraints`" in prompt
    assert "NEVER omit `reasoning_summary`" in prompt
    assert "return `evaluated_constraints` as `[]`" in prompt


@patch("app.agents.eligibility.EligibilityResult.model_validate", wraps=EligibilityResult.model_validate)
@patch("app.agents.eligibility.get_llm_provider")
@patch("app.agents.eligibility._load_prompt", return_value="system prompt")
def test_structured_response_still_uses_domain_validation(
    mock_load_prompt,
    mock_get_llm_provider,
    mock_model_validate,
):
    llm = MagicMock()
    llm.generate.return_value = _valid_transport_response()
    mock_get_llm_provider.return_value = llm
    candidate = MagicMock(candidate_id="candidate-123")
    candidate.model_dump.return_value = {"candidate_id": "candidate-123"}
    job = MagicMock(job_id="job-123")
    job.model_dump.return_value = {"job_id": "job-123"}

    result = evaluate(candidate, job)

    assert result.is_eligible is True
    mock_model_validate.assert_called_once_with(_valid_response())


def test_transport_schema_is_materially_simpler_than_domain_schema():
    domain_schema = EligibilityResult.model_json_schema()
    transport_json = json.dumps(ELIGIBILITY_TRANSPORT_SCHEMA, sort_keys=True)
    domain_json = json.dumps(domain_schema, sort_keys=True)

    assert set(ELIGIBILITY_TRANSPORT_SCHEMA["properties"]) == {
        "is_eligible",
        "evaluated_constraints",
        "reasoning_summary",
    }
    assert len(transport_json) < len(domain_json)
    for construct in ("$defs", "$ref", "anyOf", "oneOf", "allOf", "default"):
        assert construct not in transport_json


def test_transport_reconstructs_failed_constraints_and_pass_rate():
    raw_response = _valid_transport_response()
    failed = dict(raw_response["evaluated_constraints"][0])
    failed["criterion_name"] = "Required Skill"
    failed["passed"] = False
    raw_response["evaluated_constraints"].append(failed)

    payload = _transport_to_domain_payload(raw_response)
    result = EligibilityResult.model_validate(payload)

    assert result.pass_rate == 0.5
    assert [item.criterion_name for item in result.failed_constraints] == [
        "Required Skill"
    ]


@pytest.mark.parametrize("is_eligible", [True, False])
def test_zero_constraint_behavior_is_deterministic_and_preserves_eligibility(
    is_eligible,
):
    raw_response = {
        "is_eligible": is_eligible,
        "evaluated_constraints": [],
        "reasoning_summary": "No explicit constraints.",
    }

    payload = _transport_to_domain_payload(raw_response)

    assert payload["is_eligible"] is is_eligible
    assert payload["pass_rate"] == 1.0
    assert payload["failed_constraints"] == []


@pytest.mark.parametrize(
    "mutate",
    [
        lambda response: response.pop("reasoning_summary"),
        lambda response: response["evaluated_constraints"][0].update(
            {"required_value": None}
        ),
        lambda response: response["evaluated_constraints"][0].update(
            {"candidate_value": None}
        ),
        lambda response: response["evaluated_constraints"][0].update(
            {"passed": None}
        ),
        lambda response: response["evaluated_constraints"][0].pop("passed"),
        lambda response: response["evaluated_constraints"][0].update(
            {"passed": "true"}
        ),
        lambda response: response["evaluated_constraints"][0].update(
            {"severity": "informational"}
        ),
        lambda response: response.update(
            {"evaluated_constraints": ["Minimum Experience"]}
        ),
    ],
)
def test_malformed_transport_responses_fail_strict_validation(mutate):
    raw_response = _valid_transport_response()
    mutate(raw_response)

    with pytest.raises(ValidationError):
        _transport_to_domain_payload(raw_response)


def test_valid_response_passes_normalization_unchanged():
    raw_response = _valid_response()

    normalized = _normalize_constraint_formatting(raw_response)

    assert normalized == raw_response
    assert EligibilityResult.model_validate(normalized).is_eligible is True


@pytest.mark.parametrize("field_name", ["required_value", "candidate_value"])
def test_numeric_constraint_values_are_normalized_to_strings(field_name):
    raw_response = _valid_response()
    raw_response["evaluated_constraints"][0][field_name] = 2.0

    normalized = _normalize_constraint_formatting(raw_response)
    result = EligibilityResult.model_validate(normalized)

    assert getattr(result.evaluated_constraints[0], field_name) == "2.0"


def test_informational_severity_alias_is_normalized_to_info():
    raw_response = _valid_response()
    raw_response["evaluated_constraints"][0]["severity"] = "informational"

    normalized = _normalize_constraint_formatting(raw_response)
    result = EligibilityResult.model_validate(normalized)

    assert result.evaluated_constraints[0].severity.value == "info"


@pytest.mark.parametrize(
    ("field_name", "bad_value"),
    [
        ("required_value", None),
        ("candidate_value", None),
        ("passed", None),
    ],
)
def test_null_required_constraint_fields_still_fail(field_name, bad_value):
    raw_response = _valid_response()
    raw_response["evaluated_constraints"][0][field_name] = bad_value

    with pytest.raises(ValidationError):
        EligibilityResult.model_validate(_normalize_constraint_formatting(raw_response))


def test_missing_passed_still_fails():
    raw_response = _valid_response()
    del raw_response["evaluated_constraints"][0]["passed"]

    with pytest.raises(ValidationError):
        EligibilityResult.model_validate(_normalize_constraint_formatting(raw_response))


def test_failed_constraint_plain_string_still_fails():
    raw_response = _valid_response()
    raw_response["failed_constraints"] = ["Minimum Years of Experience"]

    with pytest.raises(ValidationError):
        EligibilityResult.model_validate(_normalize_constraint_formatting(raw_response))


def test_full_failed_constraint_object_passes():
    raw_response = _valid_response()
    failed_constraint = dict(raw_response["evaluated_constraints"][0])
    failed_constraint["passed"] = False
    raw_response["failed_constraints"] = [failed_constraint]

    result = EligibilityResult.model_validate(_normalize_constraint_formatting(raw_response))

    assert result.failed_constraints[0].passed is False


@patch("app.agents.eligibility.get_llm_provider")
@patch("app.agents.eligibility._load_prompt", return_value="system prompt")
def test_failed_validation_logs_redacted_diagnostic(
    mock_load_prompt,
    mock_get_llm_provider,
    caplog,
):
    raw_response = _valid_transport_response()
    raw_response["evaluated_constraints"][0]["passed"] = None
    raw_response["evaluated_constraints"][0]["candidate_value"] = "private candidate evidence"
    raw_response["api_key"] = "super-secret-key"
    llm = MagicMock()
    llm.generate.return_value = raw_response
    mock_get_llm_provider.return_value = llm
    candidate = MagicMock(candidate_id="candidate-123")
    candidate.model_dump.return_value = {"candidate_id": "candidate-123"}
    job = MagicMock(job_id="job-123")
    job.model_dump.return_value = {"job_id": "job-123"}

    with caplog.at_level(logging.DEBUG, logger="app.agents.eligibility"):
        with pytest.raises(InvalidAgentResponseError):
            evaluate(candidate, job)

    assert "Eligibility transport validation failed" in caplog.text
    assert "private candidate evidence" not in caplog.text
    assert "super-secret-key" not in caplog.text
    assert "<redacted>" in caplog.text
