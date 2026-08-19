"""
Centralized Configuration Module for OpportunityIQ.

Uses pydantic-settings to manage environment variables and application
configuration loaded from a .env file. Supports multiple LLM providers
and future infrastructure configuration.
"""

from enum import Enum
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigurationError(ValueError):
    """Raised when required application configuration is missing or invalid."""


class LLMProvider(str, Enum):
    """Supported LLM service providers."""

    GROQ = "groq"
    GEMINI = "gemini"


def _find_env_file() -> Path:
    """Locate a nearby .env file from the application module upward."""
    search_roots = [Path(__file__).resolve().parent]
    current = Path(__file__).resolve().parent

    while current != current.parent:
        search_roots.append(current)
        current = current.parent

    for base in search_roots:
        for candidate in (base / ".env", base / ".env.local"):
            if candidate.exists():
                return candidate

    return Path.cwd() / ".env"


class Settings(BaseSettings):
    """
    Application settings for OpportunityIQ.

    Environment variables are automatically loaded from `.env`.

    Attributes:
        LLM_PROVIDER: Active LLM provider.
        GROQ_API_KEY: API key for Groq.
        GEMINI_API_KEY: API key for Gemini (optional).
        MODEL_NAME: Default model used by the selected provider.
        APP_NAME: Human-readable application name.
        APP_ENV: Current application environment.
        DATA_DIRECTORY: Directory for local application data.
        DATABASE_URL: Future PostgreSQL connection string.
        QDRANT_URL: Future Qdrant endpoint.
        QDRANT_API_KEY: Future Qdrant API key.
        REDIS_URL: Future Redis connection string.
    """

    model_config = SettingsConfigDict(
        env_file=_find_env_file(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ------------------------------------------------------------------
    # LLM Configuration
    # ------------------------------------------------------------------

    LLM_PROVIDER: LLMProvider = Field(
        default=LLMProvider.GROQ,
        description="Active LLM provider.",
    )

    GROQ_API_KEY: Optional[str] = Field(
        default=None,
        description="Groq API key.",
    )

    GEMINI_API_KEY: Optional[str] = Field(
        default=None,
        description="Google Gemini API key.",
    )

    MODEL_NAME: str = Field(
        default="llama-3.3-70b-versatile",
        description="Model identifier for the selected provider.",
    )

    GROQ_MAX_RETRIES: int = Field(
        default=3,
        ge=0,
        description="Maximum application-controlled retries after a Groq rate limit.",
    )

    GROQ_BACKOFF_BASE_SECONDS: float = Field(
        default=5,
        ge=0,
        description="Base duration for Groq rate-limit exponential backoff.",
    )

    NAUKRI_SEARCH_BASE_URL: str = Field(
        default="https://www.naukri.com/jobs",
        description="Base Naukri search URL used by the ingestion provider.",
    )

    BROWSER_EXECUTABLE_PATH: Optional[str] = Field(
        default=None,
        description="Optional browser executable path for Playwright.",
    )

    BROWSER_USER_DATA_DIR: Path = Field(
        default=Path(__file__).resolve().parent.parent / "data" / "browser_profile",
        description="Persistent browser profile directory used for logged-in sessions.",
    )

    BROWSER_HEADLESS: bool = Field(
        default=True,
        description="Whether the browser should run in headless mode.",
    )

    BROWSER_NAVIGATION_TIMEOUT_MS: int = Field(
        default=30000,
        ge=1000,
        description="Navigation and page operation timeout in milliseconds.",
    )

    # ------------------------------------------------------------------
    # Application
    # ------------------------------------------------------------------

    APP_NAME: str = Field(
        default="OpportunityIQ",
        description="Human-readable application name.",
    )

    APP_ENV: str = Field(
        default="development",
        description="Current application environment.",
    )

    DATA_DIRECTORY: Path = Field(
        default=Path(__file__).resolve().parent.parent / "data",
        description="Directory used for application datasets and local files.",
    )

    # ------------------------------------------------------------------
    # Future Infrastructure
    # ------------------------------------------------------------------

    DATABASE_URL: Optional[str] = Field(
        default=None,
        description="PostgreSQL connection string.",
    )

    QDRANT_URL: Optional[str] = Field(
        default=None,
        description="Qdrant server URL.",
    )

    QDRANT_API_KEY: Optional[str] = Field(
        default=None,
        description="Qdrant API key.",
    )

    REDIS_URL: Optional[str] = Field(
        default=None,
        description="Redis connection string.",
    )

    GEMINI_EMBEDDING_MODEL: str = Field(
        default="text-embedding-004",
        description="Gemini embedding model used for job description indexing.",
    )

    QDRANT_COLLECTION_NAME: str = Field(
        default="job_chunks",
        description="Qdrant collection name used for stored job description chunks.",
    )

    CHUNK_SIZE: int = Field(
        default=500,
        ge=1,
        description="Preferred semantic chunk size for job description indexing.",
    )

    CHUNK_OVERLAP: int = Field(
        default=50,
        ge=0,
        description="Overlap applied to size-based chunk fallback logic.",
    )

    TOP_K_CHUNKS: int = Field(
        default=5,
        ge=1,
        description="Maximum number of job chunks to return from Qdrant retrieval.",
    )

    RETRIEVAL_SCORE_THRESHOLD: float = Field(
        default=0.5,
        ge=0.0,
        description="Minimum similarity score required for job chunk retrieval results.",
    )

    SCHEDULER_ENABLED: bool = Field(
        default=False,
        description="Whether the scheduled ingestion loop is enabled.",
    )

    SCHEDULER_RUN_TIMES: str = Field(
        default="08:00,20:00",
        description="Comma-separated HH:MM times for scheduled ingestion runs.",
    )

    MAX_EVALUATIONS_PER_RUN: int = Field(
        default=5,
        ge=0,
        description="Maximum persisted jobs evaluated during one scheduler run.",
    )

    EVALUATION_DELAY_SECONDS: float = Field(
        default=5,
        ge=0,
        description="Delay between scheduler evaluation attempts.",
    )


def validate_startup_config(settings_obj: Optional["Settings"] = None) -> None:
    """Validate required configuration values before the app starts."""
    active_settings = settings_obj or settings
    provider = active_settings.LLM_PROVIDER
    provider_str = provider.value if isinstance(provider, LLMProvider) else str(provider).lower()

    if provider_str == LLMProvider.GROQ.value:
        api_key = (getattr(active_settings, "GROQ_API_KEY", None) or "").strip()
        if not api_key:
            raise ConfigurationError(
                "GROQ_API_KEY is required when LLM_PROVIDER is set to 'groq'."
            )


# Singleton configuration instance
settings = Settings()
