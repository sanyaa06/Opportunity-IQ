"""Provider package for platform-specific job ingestion adapters."""

from app.ingestion.providers.naukri import NaukriProvider

__all__ = ["NaukriProvider"]
