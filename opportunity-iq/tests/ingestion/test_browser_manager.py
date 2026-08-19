"""Tests for the persistent Playwright browser manager."""

import pytest

from app.ingestion.browser import BrowserManager
from app.config import settings


class FakePage:
    def __init__(self):
        self.closed = False
        self.default_timeout = None
        self.default_navigation_timeout = None
        self.url = "about:blank"

    def is_closed(self):
        return self.closed

    def set_default_timeout(self, timeout):
        self.default_timeout = timeout

    def set_default_navigation_timeout(self, timeout):
        self.default_navigation_timeout = timeout

    async def close(self):
        self.closed = True

    async def title(self):
        return "Naukri"


class FakeContext:
    def __init__(self):
        self.pages = [FakePage()]
        self.closed = False
        self.default_timeout = None
        self.default_navigation_timeout = None

    def set_default_timeout(self, timeout):
        self.default_timeout = timeout

    def set_default_navigation_timeout(self, timeout):
        self.default_navigation_timeout = timeout

    async def new_page(self):
        page = FakePage()
        self.pages.append(page)
        return page

    async def close(self):
        self.closed = True


class FakeChromium:
    def __init__(self):
        self.calls = []
        self.context = FakeContext()

    async def launch_persistent_context(self, user_data_dir, **kwargs):
        self.calls.append({"user_data_dir": user_data_dir, **kwargs})
        return self.context


class FakePlaywright:
    def __init__(self):
        self.chromium = FakeChromium()
        self.stopped = False

    async def stop(self):
        self.stopped = True


class FakeStarter:
    def __init__(self):
        self.playwright = FakePlaywright()

    async def start(self):
        return self.playwright


@pytest.mark.asyncio
async def test_browser_manager_initialization(monkeypatch, tmp_path):
    starter = FakeStarter()
    monkeypatch.setattr("app.ingestion.browser.async_playwright", lambda: starter)

    manager = BrowserManager(
        headless=False,
        user_data_dir=tmp_path / "profile",
        navigation_timeout_ms=1234,
        browser_executable_path="/usr/bin/chromium",
    )

    page = await manager.get_page()

    assert manager.is_running is True
    assert page is starter.playwright.chromium.context.pages[0]
    assert page.default_timeout == 1234
    assert page.default_navigation_timeout == 1234
    assert starter.playwright.chromium.calls[0]["user_data_dir"] == str(tmp_path / "profile")
    assert starter.playwright.chromium.calls[0]["headless"] is False
    assert starter.playwright.chromium.calls[0]["executable_path"] == "/usr/bin/chromium"
    assert "--disable-blink-features=AutomationControlled" not in starter.playwright.chromium.calls[0]["args"]

    second_page = await manager.get_page()
    assert second_page is page

    await manager.stop()
    assert starter.playwright.chromium.context.closed is True
    assert starter.playwright.stopped is True


@pytest.mark.asyncio
async def test_browser_manager_default_profile_path():
    manager = BrowserManager()
    assert manager.user_data_dir == settings.BROWSER_USER_DATA_DIR


@pytest.mark.asyncio
async def test_browser_manager_first_run_launches_headed(monkeypatch, tmp_path):
    # Simulate first run where profile directory does not yet exist
    starter = FakeStarter()
    monkeypatch.setattr("app.ingestion.browser.async_playwright", lambda: starter)

    profile = tmp_path / "profile"
    manager = BrowserManager(headless=True, user_data_dir=profile)

    await manager.start()

    # Ensure the persistent context was launched headed for interactive login
    assert starter.playwright.chromium.calls[0]["user_data_dir"] == str(profile)
    assert starter.playwright.chromium.calls[0]["headless"] is False

    await manager.stop()
