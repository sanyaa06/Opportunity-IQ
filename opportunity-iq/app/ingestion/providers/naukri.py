"""Naukri job provider implementation."""

from __future__ import annotations
from urllib.parse import urljoin, urlparse

import logging
import re
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl, urljoin

from playwright.async_api import Error as PlaywrightError, Page

from app.config import settings
from app.ingestion.base import (
    JobProvider,
    JobProviderError,
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderParsingError,
)
from app.ingestion.browser import (
    BrowserAuthenticationError,
    BrowserManager,
    BrowserManagerError,
)

logger = logging.getLogger(__name__)

DEFAULT_SEARCH_SELECTORS = (
    "div.cust-job-tuple, div.srp-jobtuple-wrapper, div[data-job-id], article.jobTuple, div.jobTuple"
)


def _canonicalize_naukri_url(value: Optional[str]) -> str:
    if not value:
        return ""
    try:
        parsed = urlsplit(value)
        normalized_path = parsed.path.rstrip("/")
        clean_query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        for key in ("utm_source", "utm_medium", "utm_campaign", "utm_term", "gclid", "fbclid"):
            clean_query.pop(key, None)
        query = urlencode(clean_query, doseq=True)
        return urlunsplit((parsed.scheme, parsed.netloc, normalized_path, query, "")).lower()
    except Exception:
        return value.strip().lower()


def _normalize_source_id(value: Optional[str]) -> str:
    if value is None:
        return ""
    cleaned = str(value).strip()
    if not cleaned:
        return ""
    return cleaned.lower()


async def _source_id_from_card(card: Any, url: Optional[str]) -> str:
    for attr in ("data-job-id", "data-id", "data-jobid", "id"):
        try:
            value = await card.get_attribute(attr)
            if value and value.strip():
                return value.strip()
        except Exception:
            continue

    if url:
        parsed = urlsplit(url)
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        for key in ("jobid", "id", "jid", "jobId"):
            if key in query and query[key]:
                return str(query[key]).strip()

        match = re.search(r"-(\d{8,})/?$", parsed.path)
        if match:
            return match.group(1)

    return ""


SUMMARY_TITLE_SELECTORS = ("a.title", "a[class*='title']", "a.job-title", "h2 a", "h3 a")
SUMMARY_COMPANY_SELECTORS = (
    "a.comp-name",
    "div[class*='comp-name']",
    "a[class*='comp-name']",
    "a.subTitle",
    ".comp-name",
)
SUMMARY_LOCATION_SELECTORS = (
    "span[class*='loc']",
    "div[class*='loc']",
    ".locWdth",
    ".loc-wrap",
    ".location",
    "span.loc",
)
SUMMARY_EXPERIENCE_SELECTORS = (
    "span[class*='exp']",
    "div[class*='exp']",
    ".expWdth",
    ".exp-wrap",
    ".experience",
    "span.exp",
)
SUMMARY_SALARY_SELECTORS = (
    "span[class*='sal']",
    "div[class*='sal']",
    ".salWdth",
    ".sal-wrap",
    ".salary",
    "span.sal",
)
SUMMARY_POSTED_SELECTORS = (
    "span[class*='posted']",
    "div[class*='posted']",
    ".job-post-day",
    ".posted-by",
    "span.stat",
    "span.f12",
)
SUMMARY_URL_SELECTORS = ("a.title", "a[class*='title']", "a.job-title", "h2 a", "h3 a")

DETAIL_TITLE_SELECTORS = (
    "h1[class*='styles_jd-header-title']",
    "h1[class*='title']",
    "h1",
    "h1.title",
    ".jd-header-title",
)
DETAIL_COMPANY_SELECTORS = (
    "div[class*='styles_jd-header-comp-name']",
    "div[class*='comp-name']",
    "a[class*='comp-name']",
    ".jd-header-comp-name a",
    ".company-name a",
    ".company a",
    "a.comp-name",
    ".subTitle",
)
DETAIL_LOCATION_SELECTORS = (
    "div[class*='location']",
    "span[class*='location']",
    "div[class*='loc']",
    ".locWdth",
    ".loc-wrap",
    ".location",
    "span.loc",
    ".job-location",
)
DETAIL_SALARY_SELECTORS = (
    "div[class*='salary']",
    "span[class*='salary']",
    "div[class*='sal']",
    ".salWdth",
    ".sal-wrap",
    ".salary",
    "span.sal",
    ".salary-box",
)
DETAIL_EXPERIENCE_SELECTORS = (
    "div[class*='exp']",
    "span[class*='exp']",
    ".expWdth",
    ".exp-wrap",
    ".experience",
    "span.exp",
    ".job-experience",
)
DETAIL_WORKPLACE_SELECTORS = (
    "div[class*='workplace']",
    "span[class*='workplace']",
    ".workplace-type",
    ".job-workplace",
    ".work-mode",
    ".jd-work-type",
)
DETAIL_EMPLOYMENT_SELECTORS = (
    "div[class*='employment']",
    "span[class*='employment']",
    ".employment-type",
    ".job-type",
    ".jd-job-type",
)
DETAIL_POSTED_SELECTORS = (
    "div[class*='posted']",
    "span[class*='posted']",
    ".job-post-day",
    ".posted-by",
    ".posted-date",
    "span.stat",
)
DETAIL_DESCRIPTION_SELECTORS = (
    "section[class*='styles_job-desc-container']",
    "section[class*='job-desc']",
    "div[class*='job-desc']",
    ".job-desc",
    ".job-description",
    ".jd-desc",
    ".jd-desc-container",
    "section#job-desc",
)
RESPONSIBILITY_SELECTORS = (
    ".responsibilities li",
    ".job-responsibilities li",
    ".jd-responsibility li",
    ".job-desc li",
)
REQUIREMENT_SELECTORS = (
    ".requirements li",
    ".job-requirements li",
    ".jd-qualification li",
    ".jd-desc li",
)
PREFERRED_SKILL_SELECTORS = (
    ".preferred-skills li",
    ".bonus-skills li",
    ".jd-preferred li",
    ".jd-desc .tag-li",
)
APPLICATION_URL_SELECTORS = (
    "a.apply-button",
    "a.apply",
    "a[href*='apply']",
    "a[href*='applynow']",
)


class NaukriProviderError(JobProviderError):
    """Base error for Naukri provider failures."""


class NavigationError(ProviderConnectionError):
    """Raised when a Naukri page cannot be opened or scrolled."""


class ExtractionError(ProviderParsingError):
    """Raised when a Naukri result card or job detail cannot be parsed."""


class NaukriProvider(JobProvider):
    """Provider for Naukri job search and job detail extraction."""

    def __init__(
        self,
        browser_manager: Optional[BrowserManager] = None,
        search_base_url: Optional[str] = None,
        keywords: Optional[str] = None,
        location: Optional[str] = None,
    ) -> None:
        self.browser_manager = browser_manager
        self.search_base_url = search_base_url or settings.NAUKRI_SEARCH_BASE_URL
        self.keywords = keywords
        self.location = location

    async def fetch_jobs(
        self,
        keywords: Optional[str] = None,
        location: Optional[str] = None,
        experience: Optional[str] = None,
        work_mode: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch raw Naukri search result summaries."""
        logger.info("Starting Naukri search results extraction.")
        own_manager = self.browser_manager is None
        manager = self.browser_manager or BrowserManager()

        try:
            if own_manager:
                await manager.start()

            page = await manager.get_page()
            search_url = self._build_search_url(
                keywords=keywords if keywords is not None else self.keywords,
                location=location if location is not None else self.location,
                experience=experience,
                work_mode=work_mode,
            )
            await self._open_url(page, search_url)
            await manager.ensure_authenticated(page)
            await self._wait_for_results(page, manager.navigation_timeout_ms)
            await self._scroll_results(page)
            jobs = await self._extract_job_summaries(page)
            logger.info("Jobs extracted from Naukri search results.")
            return jobs
        except BrowserAuthenticationError as exc:
            err_msg = f"Naukri session expired or not authenticated: {exc}"
            raise ProviderAuthenticationError(err_msg) from exc
        except ProviderAuthenticationError:
            raise
        except (NavigationError, ExtractionError):
            raise
        except BrowserManagerError as exc:
            err_msg = f"Browser infrastructure failure during Naukri extraction: {exc}"
            raise ProviderConnectionError(err_msg) from exc
        except Exception as exc:
            err_msg = f"Unexpected Naukri job fetch failure: {exc}"
            logger.error(err_msg)
            raise NaukriProviderError(err_msg) from exc
        finally:
            if own_manager and manager is not None:
                await manager.stop()

    async def fetch_job_details(self, job_summary: dict) -> Dict[str, Any]:
        """Fetch raw job detail information for a single Naukri job summary."""
        if not isinstance(job_summary, dict) or not job_summary:
            raise ExtractionError("Job summary must be a non-empty dictionary.")

        job_url = _first_text(job_summary, ("url", "job_url", "original_url"))
        if not job_url:
            raise ExtractionError("Job summary is missing a job URL.")

        logger.info("Opening Naukri job detail page.")
        own_manager = self.browser_manager is None
        manager = self.browser_manager or BrowserManager()

        try:
            if own_manager:
                await manager.start()

            page = await manager.get_page()
            await self._open_url(page, job_url)
            await manager.ensure_authenticated(page)
            await self._wait_for_detail(page, manager.navigation_timeout_ms)
            details = await self._extract_job_details(page, job_summary)
            logger.info("Job page opened and details extracted.")
            return details
        except BrowserAuthenticationError as exc:
            err_msg = f"Naukri session expired or not authenticated: {exc}"
            raise ProviderAuthenticationError(err_msg) from exc
        except (NavigationError, ExtractionError):
            raise
        except BrowserManagerError as exc:
            err_msg = f"Browser infrastructure failure during Naukri detail fetch: {exc}"
            raise ProviderConnectionError(err_msg) from exc
        except Exception as exc:
            err_msg = f"Unexpected Naukri detail extraction failure: {exc}"
            logger.error(err_msg)
            raise NaukriProviderError(err_msg) from exc
        finally:
            if own_manager and manager is not None:
                await manager.stop()

    def _build_search_url(
        self,
        *,
        keywords: Optional[str],
        location: Optional[str],
        experience: Optional[str],
        work_mode: Optional[str],
    ) -> str:
        parts = urlsplit(self.search_base_url)
        query = dict(parse_qsl(parts.query))
        if keywords:
            query["k"] = keywords
        if location:
            query["l"] = location
        if experience:
            query["experience"] = experience
        if work_mode:
            query["wfhType"] = work_mode
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))

    async def _open_url(self, page: Page, url: str) -> None:
        try:
            logger.info("Navigation started.")
            await page.goto(url, wait_until="domcontentloaded")
        except PlaywrightError as exc:
            err_msg = f"Navigation failed for URL '{url}': {exc}"
            logger.error(err_msg)
            raise NavigationError(err_msg) from exc

    async def _wait_for_results(self, page: Page, timeout_ms: int) -> None:
        if await self._detect_access_denied(page):
            logger.warning("Naukri blocked automated access.")
            raise ProviderAuthenticationError("Naukri blocked automated access.")

        try:
            await page.wait_for_selector(DEFAULT_SEARCH_SELECTORS, timeout=timeout_ms)
            logger.info("Results loaded.")
        except PlaywrightError as exc:
            err_msg = f"Timed out waiting for search results: {exc}"
            raise ExtractionError(err_msg) from exc

    async def _wait_for_detail(self, page: Page, timeout_ms: int) -> None:
        try:
            await page.wait_for_selector(
                ", ".join(DETAIL_TITLE_SELECTORS), timeout=timeout_ms
            )
        except PlaywrightError as exc:
            err_msg = f"Timed out waiting for job detail content: {exc}"
            raise ExtractionError(err_msg) from exc

    async def _scroll_results(self, page: Page) -> None:
        try:
            previous_count = -1
            stable_rounds = 0
            for _ in range(8):
                cards = await page.query_selector_all(DEFAULT_SEARCH_SELECTORS)
                card_count = len(cards)
                if card_count == previous_count:
                    stable_rounds += 1
                else:
                    stable_rounds = 0
                    previous_count = card_count

                if stable_rounds >= 2:
                    break

                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await page.wait_for_timeout(700)
        except PlaywrightError as exc:
            err_msg = f"Failed while scrolling search results: {exc}"
            raise NavigationError(err_msg) from exc

    async def _extract_job_summaries(self, page: Page) -> List[Dict[str, Any]]:
        try:
            cards = await page.query_selector_all(DEFAULT_SEARCH_SELECTORS)
            jobs: List[Dict[str, Any]] = []
            seen_jobs: set[str] = set()
            for card in cards:
                title = await _first_text_from_element(card, SUMMARY_TITLE_SELECTORS)
                raw_company = await _first_text_from_element(card, SUMMARY_COMPANY_SELECTORS)
                company = raw_company.split("\n")[0].strip() if raw_company else None
                location = await _first_text_from_element(card, SUMMARY_LOCATION_SELECTORS)
                experience = await _first_text_from_element(card, SUMMARY_EXPERIENCE_SELECTORS)
                salary = await _first_text_from_element(card, SUMMARY_SALARY_SELECTORS)
                posted = await _first_text_from_element(card, SUMMARY_POSTED_SELECTORS)
                url = await _first_href_from_element(card, SUMMARY_URL_SELECTORS, page.url)
                source_id = await _source_id_from_card(card, url)

                canonical_url = _canonicalize_naukri_url(url)
                canonical_source_id = _normalize_source_id(source_id)
                dedupe_key = canonical_source_id if canonical_source_id else canonical_url

                if not dedupe_key:
                    continue
                if dedupe_key in seen_jobs:
                    continue
                seen_jobs.add(dedupe_key)

                jobs.append(
                    {
                        "title": title,
                        "company": company,
                        "location": location,
                        "experience": experience,
                        "salary": salary,
                        "posted": posted,
                        "url": url,
                        "source_id": source_id,
                        "source": "naukri",
                    }
                )
            logger.info("Jobs extracted.")
            return jobs
        except PlaywrightError as exc:
            err_msg = f"Failed to extract job summaries: {exc}"
            raise ExtractionError(err_msg) from exc
        except Exception as exc:
            err_msg = f"Unexpected error while extracting job summaries: {exc}"
            raise ExtractionError(err_msg) from exc

    async def _extract_job_details(self, page: Page, job_summary: dict) -> Dict[str, Any]:
        title = await _first_text_from_page(page, DETAIL_TITLE_SELECTORS)
        company = await _first_text_from_page(page, DETAIL_COMPANY_SELECTORS)
        description = await _first_text_from_page(page, DETAIL_DESCRIPTION_SELECTORS)
        responsibilities = await _extract_text_list(page, RESPONSIBILITY_SELECTORS)
        requirements = await _extract_text_list(page, REQUIREMENT_SELECTORS)
        preferred_skills = await _extract_text_list(page, PREFERRED_SKILL_SELECTORS)
        location = await _first_text_from_page(page, DETAIL_LOCATION_SELECTORS)
        salary = await _first_text_from_page(page, DETAIL_SALARY_SELECTORS)
        experience = await _first_text_from_page(page, DETAIL_EXPERIENCE_SELECTORS)
        employment_type = await _first_text_from_page(page, DETAIL_EMPLOYMENT_SELECTORS)
        workplace_type = await _first_text_from_page(page, DETAIL_WORKPLACE_SELECTORS)
        posted = await _first_text_from_page(page, DETAIL_POSTED_SELECTORS)
        application_url = await self._find_application_url(page)

        raw_company = company or job_summary.get("company")
        clean_company = raw_company.split("\n")[0].strip() if raw_company else None

        return {
            "title": title or job_summary.get("title"),
            "company": clean_company,
            "description": description,
            "responsibilities": responsibilities,
            "requirements": requirements,
            "preferred_skills": preferred_skills,
            "location": location or job_summary.get("location"),
            "salary": salary or job_summary.get("salary"),
            "experience": experience or job_summary.get("experience"),
            "employment_type": employment_type,
            "workplace_type": workplace_type,
            "posted": posted or job_summary.get("posted"),
            "application_url": application_url,
            "url": job_summary.get("url"),
            "source": "naukri",
        }

    async def _find_application_url(self, page: Page) -> Optional[str]:
     """
     Find a real application URL on a Naukri job page.

     Social-share links are explicitly ignored so they are not mistaken
     for application links.
     """
     blocked_domains = (
        "facebook.com",
        "twitter.com",
        "x.com",
        "linkedin.com/share",
        "wa.me",
        "whatsapp.com",
        "telegram.me",
        "t.me",
     )

     try:
        anchors = await page.query_selector_all("a[href]")

        for anchor in anchors:
            text = (await anchor.inner_text() or "").strip()
            href = await anchor.get_attribute("href")

            if not href:
                continue

            href = href.strip()
            if not href:
                continue

            joined = urljoin(page.url, href)

            lower_text = text.lower()
            lower_href = joined.lower()

            # Ignore social/share/contact links.
            if lower_href.startswith(("mailto:", "tel:", "javascript:")):
                continue

            if any(domain in lower_href for domain in blocked_domains):
                continue

            # Prefer explicit apply CTA text.
            if "apply" in lower_text:
                return joined

            # Only use URL-based apply detection when it genuinely looks
            # like an application endpoint, not because "apply" appears
            # somewhere inside query parameters.
            try:
                parsed = urlparse(joined)
                path = parsed.path.lower()

                if any(
                    token in path
                    for token in (
                        "/apply",
                        "/application",
                        "/apply-now",
                        "/applyjob",
                        "/job-apply",
                    )
                ):
                    return joined
            except Exception:
                continue

        return None

     except PlaywrightError:
        return None

    async def _detect_access_denied(self, page: Page) -> bool:
        try:
            title = (await page.title() or "").lower()
        except Exception:
            title = ""

        url = (page.url or "").lower()
        if "access denied" in title or "access denied" in url:
            return True
        if "errors.edgesuite.net" in url:
            return True

        try:
            content = (await page.content() or "").lower()
        except Exception:
            content = ""

        if "you don't have permission to access" in content:
            return True
        if "access denied" in content:
            return True

        return False

async def _first_text_from_element(element: Any, selectors: Iterable[str]) -> Optional[str]:
    for selector in selectors:
        try:
            child = await element.query_selector(selector)
            if child:
                text = await child.inner_text()
                if text and text.strip():
                    return text.strip()
        except Exception:
            continue
    return None


async def _first_href_from_element(
    element: Any, selectors: Iterable[str], base_url: str
) -> Optional[str]:
    for selector in selectors:
        try:
            child = await element.query_selector(selector)
            if child:
                href = await child.get_attribute("href")
                if href and href.strip():
                    return urljoin(base_url, href.strip())
        except Exception:
            continue
    return None


async def _first_text_from_page(page: Page, selectors: Iterable[str]) -> Optional[str]:
    for selector in selectors:
        try:
            element = await page.query_selector(selector)
            if element:
                text = await element.inner_text()
                if text and text.strip():
                    return text.strip()
        except Exception:
            continue
    return None


async def _extract_text_list(page: Page, selectors: Iterable[str]) -> list[str]:
    for selector in selectors:
        try:
            elements = await page.query_selector_all(selector)
            values: list[str] = []
            for element in elements:
                try:
                    text = await element.inner_text()
                    if text and text.strip():
                        values.append(text.strip())
                except Exception:
                    continue
            if values:
                return values
        except Exception:
            continue
    return []


def _first_text(raw_job: dict, keys: Iterable[str]) -> Optional[str]:
    for key in keys:
        value = raw_job.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if value is not None and not isinstance(value, (dict, list)):
            text = str(value).strip()
            if text:
                return text
    return None
