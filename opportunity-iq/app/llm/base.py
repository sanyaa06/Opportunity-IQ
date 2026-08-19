"""
Abstract Base Class for LLM Providers in Opportunity IQ.

Defines the provider-agnostic interface that all concrete LLM provider wrappers
(e.g., GeminiProvider, GroqProvider) must implement.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional


class BaseLLMProvider(ABC):
    """
    Abstract base interface for LLM provider implementations.

    Provides a unified contract for executing prompts against LLM models
    and returning structured dictionary outputs.
    """

    @abstractmethod
    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        response_schema: Optional[Dict[str, Any]] = None,
        schema_repair_instruction: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Execute a prompt against the configured LLM provider and return a parsed dictionary.

        Args:
            system_prompt: High-level system instructions guiding model behavior.
            user_prompt: Contextual user input or dataset payload to evaluate.
            temperature: Optional generation temperature override.
            response_schema: Optional JSON schema definition for structured output parsing.
            schema_repair_instruction: Optional instruction for one structured-output repair attempt.

        Returns:
            Dict[str, Any]: Parsed Python dictionary containing model responses.

        Raises:
            NotImplementedError: If not implemented by concrete provider class.
            Exception: For LLM invocation, network, or parsing failures.
        """
        pass
