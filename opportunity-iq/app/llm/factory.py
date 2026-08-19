"""
LLM Provider Factory Module.

Instantiates and returns the configured BaseLLMProvider implementation based on
settings.LLM_PROVIDER.
"""

import logging
from app.config import LLMProvider, settings, validate_startup_config
from app.llm.base import BaseLLMProvider
from app.llm.gemini import GeminiProvider
from app.llm.groq import GroqProvider

logger = logging.getLogger(__name__)


def get_llm_provider() -> BaseLLMProvider:
    """
    Factory function to retrieve the configured LLM provider instance.

    Inspects settings.LLM_PROVIDER and constructs the appropriate concrete
    BaseLLMProvider implementation.

    Returns:
        BaseLLMProvider: Configured provider instance (e.g., GeminiProvider).

    Raises:
        ValueError: If an unsupported LLM provider is configured.
    """
    validate_startup_config(settings)

    provider = settings.LLM_PROVIDER

    # Normalize provider string or enum value
    provider_str = provider.value if isinstance(provider, LLMProvider) else str(provider).lower()

    if provider_str == LLMProvider.GEMINI.value or provider_str == "gemini":
        logger.debug("Instantiating GeminiProvider")
        return GeminiProvider()

    if provider_str == LLMProvider.GROQ.value or provider_str == "groq":
        logger.debug("Instantiating GroqProvider")
        return GroqProvider()

    raise ValueError(
        f"Unsupported LLM provider requested: '{provider_str}'. "
        "Supported providers: 'gemini', 'groq'."
    )
