"""
LLM Abstraction Layer Package.

Provides a provider-independent interface for LLM services in Opportunity IQ.
"""

from app.config import ConfigurationError
from app.llm.base import BaseLLMProvider
from app.llm.factory import get_llm_provider
from app.llm.gemini import GeminiProvider
from app.llm.groq import GroqProvider

__all__ = [
    "BaseLLMProvider",
    "ConfigurationError",
    "GeminiProvider",
    "GroqProvider",
    "get_llm_provider",
]
