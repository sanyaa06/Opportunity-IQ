"""
Job Provider Base Abstraction and Exception Hierarchy for Opportunity IQ Ingestion Engine.

Defines the core abstract interface (JobProvider) that all job source provider adapters
(e.g., Naukri, LinkedIn, Instahyre) must implement to allow provider-agnostic job fetching.
"""

from abc import ABC, abstractmethod
import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


class JobProviderError(Exception):
    """
    Base exception class for all job ingestion provider errors.

    Acts as the root domain exception for failures occurring within job provider implementations.
    """

    pass


class ProviderConnectionError(JobProviderError):
    """
    Raised when connecting or communicating with the external job provider fails.

    Examples include network timeouts, DNS resolution failures, rate limiting, or connection resets.
    """

    pass


class ProviderAuthenticationError(JobProviderError):
    """
    Raised when authentication or authorization with the job provider fails.

    Examples include expired API tokens, invalid session cookies, blocked headers, or failed logins.
    """

    pass


class ProviderParsingError(JobProviderError):
    """
    Raised when parsing raw content or payload from the job provider fails.

    Examples include unexpected JSON schema changes, HTML layout modifications, or missing DOM elements.
    """

    pass


class JobProvider(ABC):
    """
    Abstract Base Class defining the contract for all external job source providers.

    Subclasses (e.g. NaukriProvider, LinkedInProvider) are responsible for encapsulating
    provider-specific retrieval mechanisms (HTTP requests, Playwright scripts, API clients)
    and returning raw JSON/dictionary payloads.

    Responsibilities:
    -----------------
    - Connect to the external job source.
    - Retrieve raw job posting data for target search parameters.
    - Return a list of unnormalized, raw job posting dictionaries.

    Implementation Boundaries:
    --------------------------
    - MUST NOT perform data validation, normalization, or conversion into domain objects (e.g., JobPosting).
    - MUST NOT perform persistence, embedding generation, or LLM evaluation.
    - MUST catch provider-specific exceptions (e.g., httpx, Playwright, BeautifulSoup errors)
      and wrap/re-raise them using the domain exception hierarchy (JobProviderError subclasses).
    """

    @abstractmethod
    async def fetch_jobs(self) -> List[Dict[str, Any]]:
        """
        Fetch raw job postings from the external job provider.

        Returns
        -------
        List[Dict[str, Any]]
            A list of raw dictionary objects representing job listings directly
            from the provider payload (un-normalized).

        Raises
        ------
        ProviderConnectionError
            If network or connection failures occur while contacting the provider.
        ProviderAuthenticationError
            If credentials, session state, or API authorization fails.
        ProviderParsingError
            If the provider payload or layout cannot be parsed into raw dictionaries.
        JobProviderError
            For any other generic or unexpected failure during job retrieval.
        """
        pass
