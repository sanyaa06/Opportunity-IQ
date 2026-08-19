"""
Tests for the Groq LLM provider.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

import pytest

from app.config import ConfigurationError, LLMProvider, Settings, settings
from app.llm.factory import get_llm_provider
from app.llm.groq import (
    AuthenticationError,
    GroqProvider,
    InvalidJSONResponseError,
    RateLimitError,
    StructuredOutputError,
    UnexpectedGroqError,
)


class FakeMessage:
    def __init__(self, content):
        self.content = content


class FakeChoice:
    def __init__(self, content):
        self.message = FakeMessage(content)


class FakeResponse:
    def __init__(self, content):
        self.choices = [FakeChoice(content)]


class FakeCompletions:
    def __init__(self, response):
        self.response = response
        self.last_kwargs = None

    def create(self, **kwargs):
        self.last_kwargs = kwargs
        return self.response


class FakeChat:
    def __init__(self, response):
        self.completions = FakeCompletions(response)


class FakeGroqClient:
    def __init__(self, api_key):
        self.api_key = api_key
        self.chat = FakeChat(FakeResponse('{"status": "ok"}'))


class FakeInvalidJSONClient(FakeGroqClient):
    def __init__(self, api_key):
        self.api_key = api_key
        self.chat = FakeChat(FakeResponse("not-json"))


class FakeStatusError(Exception):
    def __init__(self, status_code, *, headers=None, message="provider error", body=None):
        super().__init__(message)
        self.status_code = status_code
        self.response = SimpleNamespace(status_code=status_code, headers=headers or {})
        self.body = body


class SequencedCompletions:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.call_count = 0
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes[self.call_count]
        self.call_count += 1
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _provider_with_outcomes(outcomes):
    provider = GroqProvider(api_key="test-key", model_name="test-model")
    completions = SequencedCompletions(outcomes)
    provider._client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return provider, completions


def test_settings_loads_dotenv_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "LLM_PROVIDER=groq\nGROQ_API_KEY=test-key\nMODEL_NAME=test-model\n",
        encoding="utf-8",
    )

    loaded_settings = Settings(_env_file=env_file)

    assert loaded_settings.LLM_PROVIDER == LLMProvider.GROQ
    assert loaded_settings.GROQ_API_KEY == "test-key"
    assert loaded_settings.MODEL_NAME == "test-model"


def test_groq_provider_requires_configuration(monkeypatch):
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    monkeypatch.setattr(settings, "MODEL_NAME", "test-model")
    monkeypatch.setattr(settings, "LLM_PROVIDER", LLMProvider.GROQ)

    with pytest.raises(ConfigurationError, match="GROQ_API_KEY is required"):
        GroqProvider()


def test_groq_provider_initializes_from_settings(monkeypatch):
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(settings, "MODEL_NAME", "test-model")
    monkeypatch.setattr(settings, "LLM_PROVIDER", LLMProvider.GROQ)

    provider = GroqProvider()

    assert provider.api_key == "test-key"
    assert provider.model_name == "test-model"


def test_groq_provider_parses_json(monkeypatch):
    fake_client = FakeGroqClient("test-key")
    fake_client.chat = FakeChat(FakeResponse('{"status": "ok"}'))
    monkeypatch.setattr("app.llm.groq.GroqClient", lambda **kwargs: fake_client)

    provider = GroqProvider(api_key="test-key", model_name="test-model")
    provider._client = None

    result = provider.generate(system_prompt="system", user_prompt="user")

    assert result == {"status": "ok"}
    assert fake_client.chat.completions.last_kwargs["model"] == "test-model"
    assert fake_client.chat.completions.last_kwargs["response_format"] == {"type": "json_object"}


def test_groq_provider_uses_strict_json_schema_when_supplied(monkeypatch):
    fake_client = FakeGroqClient("test-key")
    monkeypatch.setattr("app.llm.groq.GroqClient", lambda **kwargs: fake_client)
    provider = GroqProvider(api_key="test-key", model_name="openai/gpt-oss-20b")
    response_schema = {
        "type": "object",
        "properties": {
            "status": {"type": "string"},
            "detail": {"type": ["string", "null"], "default": None},
        },
        "required": ["status"],
    }

    result = provider.generate(
        system_prompt="system",
        user_prompt="user",
        response_schema=response_schema,
    )

    assert result == {"status": "ok"}
    assert fake_client.chat.completions.last_kwargs["response_format"] == {
        "type": "json_schema",
        "json_schema": {
            "name": "structured_response",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "status": {"type": "string"},
                    "detail": {"type": ["string", "null"]},
                },
                "required": ["status", "detail"],
                "additionalProperties": False,
            },
        },
    }
    assert "default" in response_schema["properties"]["detail"]


def test_groq_provider_missing_api_key(monkeypatch):
    monkeypatch.setattr("app.llm.groq.GroqClient", lambda **kwargs: FakeGroqClient(kwargs["api_key"]))
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    monkeypatch.setattr(settings, "LLM_PROVIDER", LLMProvider.GROQ)

    with pytest.raises(ConfigurationError, match="GROQ_API_KEY is required"):
        GroqProvider(api_key="", model_name="test-model")


def test_groq_provider_invalid_json(monkeypatch):
    fake_client = FakeInvalidJSONClient("test-key")
    monkeypatch.setattr("app.llm.groq.GroqClient", lambda **kwargs: fake_client)
    provider = GroqProvider(api_key="test-key", model_name="test-model")

    with pytest.raises(InvalidJSONResponseError):
        provider.generate(system_prompt="system", user_prompt="user")


def test_factory_returns_groq_provider(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", LLMProvider.GROQ)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(settings, "MODEL_NAME", "test-model")
    monkeypatch.setattr("app.llm.factory.GroqProvider", GroqProvider)

    provider = get_llm_provider()

    assert isinstance(provider, GroqProvider)


def test_groq_sdk_retries_are_disabled(monkeypatch):
    client_factory = MagicMock(return_value=FakeGroqClient("test-key"))
    monkeypatch.setattr("app.llm.groq.GroqClient", client_factory)
    provider = GroqProvider(api_key="test-key", model_name="test-model")

    provider._get_client()

    client_factory.assert_called_once_with(api_key="test-key", max_retries=0)


def test_rate_limit_retries_with_retry_after(monkeypatch):
    rate_limit = FakeStatusError(429, headers={"retry-after": "7"})
    provider, completions = _provider_with_outcomes(
        [rate_limit, FakeResponse('{"status": "ok"}')]
    )
    monkeypatch.setattr(settings, "GROQ_MAX_RETRIES", 3)
    sleep = MagicMock()
    monkeypatch.setattr("app.llm.groq.time.sleep", sleep)

    result = provider.generate(system_prompt="system", user_prompt="user")

    assert result == {"status": "ok"}
    assert completions.call_count == 2
    sleep.assert_called_once_with(7.0)


def test_rate_limit_uses_exponential_backoff_and_caps_retries(monkeypatch):
    rate_limits = [FakeStatusError(429) for _ in range(3)]
    provider, completions = _provider_with_outcomes(rate_limits)
    monkeypatch.setattr(settings, "GROQ_MAX_RETRIES", 2)
    monkeypatch.setattr(settings, "GROQ_BACKOFF_BASE_SECONDS", 5)
    sleep = MagicMock()
    monkeypatch.setattr("app.llm.groq.time.sleep", sleep)

    with pytest.raises(RateLimitError, match="exhausted after 2 retries") as exc_info:
        provider.generate(system_prompt="system", user_prompt="user")

    assert isinstance(exc_info.value.__cause__, FakeStatusError)
    assert completions.call_count == 3
    assert sleep.call_args_list == [call(5), call(10)]


@pytest.mark.parametrize(
    ("error", "expected_error"),
    [
        (FakeStatusError(400, message="json schema invalid"), UnexpectedGroqError),
        (FakeStatusError(404, message="model_not_found"), UnexpectedGroqError),
    ],
)
def test_non_rate_limit_status_errors_are_not_retried(
    monkeypatch,
    error,
    expected_error,
):
    provider, completions = _provider_with_outcomes([error])
    monkeypatch.setattr(settings, "GROQ_MAX_RETRIES", 3)
    sleep = MagicMock()
    monkeypatch.setattr("app.llm.groq.time.sleep", sleep)

    with pytest.raises(expected_error):
        provider.generate(
            system_prompt="system",
            user_prompt="user",
            response_schema={"type": "object", "properties": {}},
            schema_repair_instruction="Repair schema.",
        )

    assert completions.call_count == 1
    sleep.assert_not_called()


def test_authentication_error_is_not_retried(monkeypatch):
    error = type("AuthenticationError", (Exception,), {})("invalid credentials")
    provider, completions = _provider_with_outcomes([error])
    sleep = MagicMock()
    monkeypatch.setattr("app.llm.groq.time.sleep", sleep)

    with pytest.raises(AuthenticationError):
        provider.generate(
            system_prompt="system",
            user_prompt="user",
            response_schema={"type": "object", "properties": {}},
            schema_repair_instruction="Repair schema.",
        )

    assert completions.call_count == 1
    sleep.assert_not_called()


def _schema_failure():
    return FakeStatusError(
        400,
        message="Failed to validate JSON",
        body={"error": {"code": "json_validate_failed", "failed_generation": ""}},
    )


def test_schema_failure_retries_once_and_returns_second_success():
    provider, completions = _provider_with_outcomes(
        [_schema_failure(), FakeResponse('{"status": "ok"}')]
    )
    schema = {"type": "object", "properties": {"status": {"type": "string"}}}
    instruction = "Return every required field."

    result = provider.generate(
        system_prompt="system",
        user_prompt="user",
        response_schema=schema,
        schema_repair_instruction=instruction,
    )

    assert result == {"status": "ok"}
    assert completions.call_count == 2
    assert completions.calls[0]["response_format"] == completions.calls[1]["response_format"]
    assert completions.calls[1]["messages"][-1] == {
        "role": "system",
        "content": instruction,
    }


def test_second_schema_failure_raises_after_two_total_attempts():
    provider, completions = _provider_with_outcomes([_schema_failure(), _schema_failure()])

    with pytest.raises(StructuredOutputError, match="one schema repair retry") as exc_info:
        provider.generate(
            system_prompt="system",
            user_prompt="user",
            response_schema={"type": "object", "properties": {}},
            schema_repair_instruction="Repair schema.",
        )

    assert completions.call_count == 2
    assert isinstance(exc_info.value.__cause__, FakeStatusError)


def test_rate_limit_does_not_consume_schema_repair_budget(monkeypatch):
    provider, completions = _provider_with_outcomes(
        [
            FakeStatusError(429, headers={"retry-after": "0"}),
            _schema_failure(),
            FakeResponse('{"status": "ok"}'),
        ]
    )
    monkeypatch.setattr(settings, "GROQ_MAX_RETRIES", 1)
    sleep = MagicMock()
    monkeypatch.setattr("app.llm.groq.time.sleep", sleep)

    result = provider.generate(
        system_prompt="system",
        user_prompt="user",
        response_schema={"type": "object", "properties": {}},
        schema_repair_instruction="Repair schema.",
    )

    assert result == {"status": "ok"}
    assert completions.call_count == 3
    sleep.assert_called_once_with(0.0)


def test_generic_400_is_not_schema_retried():
    error = FakeStatusError(
        400,
        message="bad request",
        body={"error": {"code": "invalid_request_error"}},
    )
    provider, completions = _provider_with_outcomes([error])

    with pytest.raises(UnexpectedGroqError):
        provider.generate(
            system_prompt="system",
            user_prompt="user",
            response_schema={"type": "object", "properties": {}},
            schema_repair_instruction="Repair schema.",
        )

    assert completions.call_count == 1
