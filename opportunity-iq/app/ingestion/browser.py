"""Browser lifecycle manager for persistent, logged-in scraping sessions."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from playwright.async_api import (
    BrowserContext,
    Error as PlaywrightError,
    Page,
    Playwright,
    async_playwright,
)

from app.config import settings

logger = logging.getLogger(__name__)


class BrowserManagerError(Exception):
    """Base exception for browser lifecycle failures."""


class BrowserLaunchError(BrowserManagerError):
    """Raised when the browser runtime cannot be started."""


class BrowserContextError(BrowserManagerError):
    """Raised when a persistent browser context cannot be created or used."""


class BrowserPageError(BrowserManagerError):
    """Raised when a browser page cannot be created or reused."""


class BrowserNavigationError(BrowserManagerError):
    """Raised when navigation fails or a session is no longer valid."""


class BrowserAuthenticationError(BrowserManagerError):
    """Raised when the browser session appears to be logged out or expired."""


class BrowserManager:
    """Manage a persistent Playwright browser profile for logged-in sessions."""

    def __init__(
        self,
        *,
        headless: Optional[bool] = None,
        user_data_dir: Optional[str | Path] = None,
        navigation_timeout_ms: Optional[int] = None,
        browser_executable_path: Optional[str] = None,
    ) -> None:
        self.headless = settings.BROWSER_HEADLESS if headless is None else headless
        self.user_data_dir = Path(user_data_dir or settings.BROWSER_USER_DATA_DIR)
        self.navigation_timeout_ms = (
            settings.BROWSER_NAVIGATION_TIMEOUT_MS
            if navigation_timeout_ms is None
            else navigation_timeout_ms
        )
        self.browser_executable_path = (
            browser_executable_path
            if browser_executable_path is not None
            else settings.BROWSER_EXECUTABLE_PATH
        )

        self._playwright: Optional[Playwright] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None

    @property
    def is_running(self) -> bool:
        return self._context is not None

    async def start(self) -> "BrowserManager":
        if self.is_running:
            return self

        try:
            # Determine whether this is a first-run (no existing profile files).
            existed = self.user_data_dir.exists()
            had_files = False
            if existed:
                try:
                    had_files = any(self.user_data_dir.iterdir())
                except Exception:
                    had_files = False

            first_run = not existed or not had_files

            # Ensure the profile directory exists before launching Playwright.
            self.user_data_dir.mkdir(parents=True, exist_ok=True)
            logger.info("Browser initialized.")
            self._playwright = await async_playwright().start()

            # Decide whether to launch headed for an interactive first-run login.
            launch_headless = self.headless
            if first_run and self.headless:
                launch_headless = False
                logger.info(
                    "First-run detected: launching headed browser for interactive login. "
                    "Please sign in to Naukri; session will persist to %s",
                    str(self.user_data_dir),
                )

            launch_kwargs: dict[str, Any] = {
                "headless": launch_headless,
            }
            if self.browser_executable_path:
                launch_kwargs["executable_path"] = self.browser_executable_path

            launch_kwargs.setdefault(
                "user_agent",
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36",
            )
            launch_kwargs.setdefault("args", ["--no-sandbox"])
            launch_kwargs.setdefault("viewport", {"width": 1280, "height": 800})

            self._context = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.user_data_dir),
                **launch_kwargs,
            )
            self._context.set_default_timeout(self.navigation_timeout_ms)
            self._context.set_default_navigation_timeout(self.navigation_timeout_ms)
            return self
        except PlaywrightError as exc:
            err_msg = f"Failed to launch browser context: {exc}"
            logger.error(err_msg)
            await self.stop()
            raise BrowserLaunchError(err_msg) from exc
        except Exception as exc:
            err_msg = f"Unexpected browser startup failure: {exc}"
            logger.error(err_msg)
            await self.stop()
            raise BrowserLaunchError(err_msg) from exc

    async def get_page(self) -> Page:
        if not self.is_running:
            await self.start()

        if self._context is None:
            raise BrowserContextError("Persistent browser context is unavailable.")

        try:
            if self._page is not None and not self._page.is_closed():
                return self._page

            if self._context.pages:
                page = self._context.pages[0]
                if page.is_closed():
                    page = await self._context.new_page()
            else:
                page = await self._context.new_page()

            page.set_default_timeout(self.navigation_timeout_ms)
            page.set_default_navigation_timeout(self.navigation_timeout_ms)
            self._page = page
            logger.info("Browser page acquired.")
            return page
        except PlaywrightError as exc:
            err_msg = f"Failed to acquire browser page: {exc}"
            logger.error(err_msg)
            raise BrowserPageError(err_msg) from exc
        except Exception as exc:
            err_msg = f"Unexpected error acquiring browser page: {exc}"
            logger.error(err_msg)
            raise BrowserPageError(err_msg) from exc

    async def ensure_authenticated(self, page: Page) -> None:
        current_url = (page.url or "").lower()
        current_title = ""
        try:
            current_title = (await page.title()).lower()
        except Exception:
            current_title = ""

        auth_markers = ("login", "signin", "sign-in", "auth", "expired", "logout")
        if any(marker in current_url for marker in auth_markers) or any(
            marker in current_title for marker in auth_markers
        ):
            raise BrowserAuthenticationError(
                "Browser session appears to be expired or unauthenticated."
            )

    async def close_page(self, page: Page) -> None:
        try:
            if not page.is_closed():
                await page.close()
        except Exception as exc:
            logger.error("Error closing browser page: %s", exc)
        finally:
            if self._page is page:
                self._page = None

    async def close_context(self, context: BrowserContext) -> None:
        try:
            await context.close()
        except Exception as exc:
            logger.error("Error closing browser context: %s", exc)

    async def stop(self) -> None:
        if self._page is not None:
            await self.close_page(self._page)

        if self._context is not None:
            await self.close_context(self._context)
            self._context = None

        if self._playwright is not None:
            try:
                await self._playwright.stop()
            except Exception as exc:
                logger.error("Error stopping Playwright runtime: %s", exc)
            finally:
                self._playwright = None

    async def new_page(self, **_: Any) -> Page:
        return await self.get_page()

    async def __aenter__(self) -> "BrowserManager":
        await self.start()
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        await self.stop()
