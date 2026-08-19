"""Compatibility wrapper for the Naukri provider."""

from app.ingestion.providers.naukri import ExtractionError, NavigationError, NaukriProvider

__all__ = ["ExtractionError", "NavigationError", "NaukriProvider"]
