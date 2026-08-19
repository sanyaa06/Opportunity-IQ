"""
Groq LLM Provider Implementation.

Encapsulates Groq SDK interactions using application configuration from
app.config.settings and returns normalized Python dictionary outputs.
"""

import json
import logging
import time
from copy import deepcopy
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, Optional

from app.config import ConfigurationError, LLMProvider, settings
from app.llm.base import BaseLLMProvider

try:
    from groq import Groq as GroqClient
except Exception:  # pragma: no cover - import guarded for environments without the SDK
    GroqClient = None

logger = logging.getLogger(__name__)
_MAX_RETRY_AFTER_SECONDS = 300.0


def _prepare_strict_schema(response_schema: Dict[str, Any]) -> Dict[str, Any]:
    """Copy and adapt a JSON schema to Groq strict structured-output rules."""
    strict_schema = deepcopy(response_schema)

    def prepare(node: Any) -> None:
        if isinstance(node, dict):
            node.pop("default", None)
            properties = node.get("properties")
            if node.get("type") == "object" and isinstance(properties, dict):
                node["required"] = list(properties)
                node["additionalProperties"] = False
            for value in node.values():
                prepare(value)
        elif isinstance(node, list):
            for item in node:
                prepare(item)

    prepare(strict_schema)
    return strict_schema


class GroqProviderError(Exception):
    """Base exception class for Groq provider errors."""

    pass


class MissingAPIKeyError(GroqProviderError):
    """Raised when the Groq API key is missing."""

    pass


class AuthenticationError(GroqProviderError):
    """Raised when Groq authentication fails."""

    pass


class NetworkError(GroqProviderError):
    """Raised when a network-level Groq request fails."""

    pass


class TimeoutError(GroqProviderError):
    """Raised when a Groq request times out."""

    pass


class RateLimitError(GroqProviderError):
    """Raised when Groq rate-limit retries are exhausted."""

    pass


class InvalidJSONResponseError(GroqProviderError):
    """Raised when Groq returns content that cannot be parsed as JSON."""

    pass


class StructuredOutputError(GroqProviderError):
    """Raised when Groq structured output fails after one repair attempt."""

    pass


class UnexpectedGroqError(GroqProviderError):
    """Raised when Groq returns an unexpected failure."""

    pass


class GroqProvider(BaseLLMProvider):
    """
    Concrete LLM provider for Groq.

    Reads GROQ_API_KEY and MODEL_NAME from application settings, initializes the
    SDK client lazily, and returns parsed JSON dictionaries for downstream
    schema validation.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> None:
        provider = settings.LLM_PROVIDER
        provider_str = provider.value if isinstance(provider, LLMProvider) else str(provider).lower()

        supplied_api_key = (api_key or "").strip()
        if not supplied_api_key and provider_str == LLMProvider.GROQ.value:
            configured_key = (settings.GROQ_API_KEY or "").strip()
            if not configured_key:
                raise ConfigurationError(
                    "GROQ_API_KEY is required when LLM_PROVIDER is set to 'groq'."
                )

        self.api_key = supplied_api_key or settings.GROQ_API_KEY
        self.model_name = model_name or settings.MODEL_NAME
        self._client: Any | None = None

        logger.info("Groq provider initialized.")

    def _get_client(self) -> Any:
        """Create the Groq client lazily."""
        if self._client is not None:
            return self._client

        if not self.api_key:
            raise MissingAPIKeyError(
                "Cannot execute Groq request: GROQ_API_KEY is not configured."
            )

        if GroqClient is None:
            raise GroqProviderError(
                "Groq SDK is not installed. Add the 'groq' package to enable this provider."
            )

        try:
            # Application retries below are the single bounded retry layer.
            self._client = GroqClient(api_key=self.api_key, max_retries=0)
            return self._client
        except Exception as exc:
            raise UnexpectedGroqError(
                f"Failed to initialize Groq client: {exc}"
            ) from exc

    @staticmethod
    def _classify_provider_error(exc: Exception) -> GroqProviderError:
        """Map provider exceptions to the module-level error hierarchy."""
        exc_name = type(exc).__name__.lower()
        message = str(exc)

        if "auth" in exc_name:
            return AuthenticationError(f"Groq authentication failed: {message}")
        if "timeout" in exc_name:
            return TimeoutError(f"Groq request timed out: {message}")
        if "connection" in exc_name or "network" in exc_name:
            return NetworkError(f"Groq network request failed: {message}")
        return UnexpectedGroqError(f"Unexpected Groq failure: {message}")

    @staticmethod
    def _is_rate_limit_error(exc: Exception) -> bool:
        """Return whether an SDK exception represents HTTP 429."""
        status_code = getattr(exc, "status_code", None)
        response = getattr(exc, "response", None)
        response_status = getattr(response, "status_code", None)
        return (
            status_code == 429
            or response_status == 429
            or type(exc).__name__ == "RateLimitError"
        )

    @staticmethod
    def _retry_after_seconds(exc: Exception) -> Optional[float]:
        """Parse a bounded Retry-After delta or HTTP date from a provider error."""
        response = getattr(exc, "response", None)
        headers = getattr(response, "headers", None)
        if not headers:
            return None
        value = headers.get("retry-after") or headers.get("Retry-After")
        if value is None:
            return None

        try:
            seconds = float(value)
        except (TypeError, ValueError):
            try:
                retry_at = parsedate_to_datetime(str(value))
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                seconds = (retry_at - datetime.now(timezone.utc)).total_seconds()
            except (TypeError, ValueError, OverflowError):
                return None

        if seconds < 0:
            return None
        return min(seconds, _MAX_RETRY_AFTER_SECONDS)

    @staticmethod
    def _provider_error_code(exc: Exception) -> Optional[str]:
        """Extract a provider error code without exposing response content."""
        body = getattr(exc, "body", None)
        if not isinstance(body, dict):
            return None
        error = body.get("error", body)
        if not isinstance(error, dict):
            return None
        code = error.get("code")
        return str(code) if code is not None else None

    @classmethod
    def _is_schema_generation_error(cls, exc: Exception) -> bool:
        """Return whether Groq rejected a structured generation against its schema."""
        status_code = getattr(exc, "status_code", None)
        response = getattr(exc, "response", None)
        response_status = getattr(response, "status_code", None)
        return (
            (status_code == 400 or response_status == 400)
            and cls._provider_error_code(exc) == "json_validate_failed"
        )

    @staticmethod
    def _schema_diagnostic(exc: Exception) -> str:
        """Return a compact non-sensitive schema failure diagnostic."""
        code = GroqProvider._provider_error_code(exc) or "unknown"
        return f"code={code}"

    def _create_with_rate_limit_retries(
        self,
        client: Any,
        request_kwargs: Dict[str, Any],
    ) -> Any:
        """Execute one request with the existing bounded HTTP 429 behavior."""
        max_retries = settings.GROQ_MAX_RETRIES
        for retry_index in range(max_retries + 1):
            try:
                return client.chat.completions.create(**request_kwargs)
            except Exception as exc:
                if not self._is_rate_limit_error(exc):
                    raise
                if retry_index >= max_retries:
                    logger.error("Groq rate limit retries exhausted.")
                    raise RateLimitError(
                        f"Groq rate limit retries exhausted after {max_retries} retries"
                    ) from exc

                retry_after = self._retry_after_seconds(exc)
                wait_seconds = (
                    retry_after
                    if retry_after is not None
                    else settings.GROQ_BACKOFF_BASE_SECONDS * (2**retry_index)
                )
                logger.warning(
                    "Groq rate limit; retry %s/%s in %.2f seconds.",
                    retry_index + 1,
                    max_retries,
                    wait_seconds,
                )
                time.sleep(wait_seconds)

        raise AssertionError("Groq retry loop exited unexpectedly")  # pragma: no cover

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        response_schema: Optional[Dict[str, Any]] = None,
        schema_repair_instruction: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Generate structured output using the Groq Chat Completions API.

        Args:
            system_prompt: System context instructions for the Groq model.
            user_prompt: Input query or context payload for the request.
            temperature: Optional generation temperature override.
            response_schema: Optional JSON schema for strict structured output.
            schema_repair_instruction: Optional instruction for one schema repair retry.

        Returns:
            Dict[str, Any]: Parsed JSON response from Groq.

        Raises:
            MissingAPIKeyError: If the Groq API key is not configured.
            AuthenticationError: If Groq rejects the configured API key.
            NetworkError: If a network failure occurs.
            TimeoutError: If the request times out.
            InvalidJSONResponseError: If the model response is not valid JSON.
            UnexpectedGroqError: For all other provider failures.
        """
        client = self._get_client()

        logger.info("Groq request started.")

        response_format: Dict[str, Any]
        if response_schema is not None:
            response_format = {
                "type": "json_schema",
                "json_schema": {
                    "name": "structured_response",
                    "strict": True,
                    "schema": _prepare_strict_schema(response_schema),
                },
            }
        else:
            response_format = {"type": "json_object"}

        request_kwargs: Dict[str, Any] = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": response_format,
        }
        if temperature is not None:
            request_kwargs["temperature"] = temperature

        schema_attempt = 0
        while True:
            try:
                if response_schema is not None:
                    logger.debug(
                        "Groq structured-output attempt %s.",
                        schema_attempt + 1,
                    )
                response = self._create_with_rate_limit_retries(client, request_kwargs)
                logger.info("Groq response received.")
                break
            except GroqProviderError:
                raise
            except Exception as exc:
                is_repairable = (
                    response_schema is not None
                    and bool(schema_repair_instruction)
                    and self._is_schema_generation_error(exc)
                )
                if is_repairable and schema_attempt == 0:
                    schema_attempt = 1
                    logger.warning(
                        "Groq structured output rejected; retrying once (%s).",
                        self._schema_diagnostic(exc),
                    )
                    request_kwargs["messages"] = [
                        *request_kwargs["messages"],
                        {"role": "system", "content": schema_repair_instruction},
                    ]
                    continue
                if is_repairable:
                    logger.error("Groq structured output repair failed.")
                    raise StructuredOutputError(
                        "Groq structured output failed after one schema repair retry"
                    ) from exc

                classified_error = self._classify_provider_error(exc)
                logger.error("Groq request failed.")
                raise classified_error from exc

        try:
            choices = getattr(response, "choices", None)
            if not choices:
                raise InvalidJSONResponseError(
                    "Groq response did not contain any completion choices."
                )

            message = getattr(choices[0], "message", None)
            content = getattr(message, "content", None)
            if content is None:
                raise InvalidJSONResponseError(
                    "Groq response did not include message content."
                )

            if isinstance(content, dict):
                parsed_content = content
            else:
                parsed_content = json.loads(content)

            if not isinstance(parsed_content, dict):
                raise InvalidJSONResponseError(
                    f"Expected JSON object response from Groq, got {type(parsed_content).__name__}."
                )

            logger.info("Groq JSON parsed successfully.")
            return parsed_content
        except json.JSONDecodeError as exc:
            logger.error("Groq request failed.")
            raise InvalidJSONResponseError(
                f"Groq response was not valid JSON: {exc}"
            ) from exc
        except GroqProviderError:
            raise
        except Exception as exc:
            logger.error("Groq request failed.")
            raise UnexpectedGroqError(
                f"Failed to parse Groq response: {exc}"
            ) from exc
