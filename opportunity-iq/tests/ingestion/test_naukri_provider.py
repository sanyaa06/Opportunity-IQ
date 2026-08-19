"""Tests for the Naukri ingestion provider."""

import pytest

from app.ingestion.providers.naukri import DEFAULT_SEARCH_SELECTORS, NaukriProvider


class FakeResponse:
    def __init__(self, ok=True, status=200):
        self.ok = ok
        self.status = status


class FakeElement:
    def __init__(self, text=None, href=None, children=None):
        self._text = text
        self._href = href
        self._children = children or {}

    async def inner_text(self):
        return self._text

    async def get_attribute(self, attribute):
        if attribute == "href":
            return self._href
        return None

    async def query_selector(self, selector):
        return self._children.get(selector)


class FakePage:
    def __init__(self):
        self.url = "about:blank"
        self.goto_calls = []
        self.selector_map = {}
        self.selector_all_map = {}
        self.scroll_calls = 0
        self.timeout_ms = None

    def set_default_timeout(self, timeout):
        self.timeout_ms = timeout

    def set_default_navigation_timeout(self, timeout):
        self.timeout_ms = timeout

    async def goto(self, url, wait_until=None):
        self.goto_calls.append((url, wait_until))
        self.url = url
        return FakeResponse()

    async def wait_for_selector(self, selector, timeout=None):
        return None

    async def wait_for_timeout(self, timeout):
        return None

    async def evaluate(self, script):
        self.scroll_calls += 1
        return None

    async def query_selector(self, selector):
        value = self.selector_map.get(selector)
        if isinstance(value, list):
            return value[0] if value else None
        return value

    async def query_selector_all(self, selector):
        return self.selector_all_map.get(selector, [])


class FakeBrowserManager:
    def __init__(self, page=None):
        self.page = page
        self.navigation_timeout_ms = 1000
        self.started = False
        self.stopped = False
        self.pages = []

    async def start(self):
        self.started = True

    async def stop(self):
        self.stopped = True

    async def get_page(self):
        if self.page is None:
            self.page = FakePage()
        return self.page

    async def new_page(self):
        page = FakePage()
        if self.page is not None:
            page.selector_map = getattr(self.page, "selector_map", {}).copy()
            page.selector_all_map = getattr(self.page, "selector_all_map", {}).copy()
        self.pages.append(page)
        self.page = page
        return page

    async def ensure_authenticated(self, page):
        return None


@pytest.mark.asyncio
async def test_naukri_provider_fetch_jobs_extracts_summary():
    card = FakeElement(
        children={
            "a.title": FakeElement(text="Backend Developer", href="/job-123"),
            "a.comp-name": FakeElement(text="Example Corp"),
            ".locWdth": FakeElement(text="Bengaluru, India"),
            ".expWdth": FakeElement(text="3-5 Yrs"),
            ".salWdth": FakeElement(text="10-15 LPA"),
            ".job-post-day": FakeElement(text="2 days ago"),
        }
    )
    page = FakePage()
    page.selector_all_map = {
        DEFAULT_SEARCH_SELECTORS: [card]
    }
    manager = FakeBrowserManager(page)
    provider = NaukriProvider(browser_manager=manager, search_base_url="https://www.naukri.com/jobs")

    jobs = await provider.fetch_jobs(keywords="backend developer", location="india", experience="3", work_mode="hybrid")

    assert len(jobs) == 1
    assert jobs[0]["title"] == "Backend Developer"
    assert jobs[0]["company"] == "Example Corp"
    assert jobs[0]["location"] == "Bengaluru, India"
    assert jobs[0]["experience"] == "3-5 Yrs"
    assert jobs[0]["salary"] == "10-15 LPA"
    assert jobs[0]["posted"] == "2 days ago"
    assert jobs[0]["url"] == "https://www.naukri.com/job-123"
    assert page.goto_calls[0][0].startswith("https://www.naukri.com/jobs?")
    assert "k=backend+developer" in page.goto_calls[0][0]
    assert "l=india" in page.goto_calls[0][0]
    assert "experience=3" in page.goto_calls[0][0]
    assert "wfhType=hybrid" in page.goto_calls[0][0]


@pytest.mark.asyncio
async def test_naukri_provider_fetch_jobs_raises_on_access_denied():
    page = FakePage()
    page.url = "https://www.naukri.com/jobs"
    async def title():
        return "Access Denied"
    page.title = title
    page.content = lambda: "<html><body><h1>Access Denied</h1><p>You don't have permission to access \"http://www.naukri.com/jobs\"</p></body></html>"
    manager = FakeBrowserManager(page)
    provider = NaukriProvider(browser_manager=manager, search_base_url="https://www.naukri.com/jobs")

    with pytest.raises(Exception) as exc_info:
        await provider.fetch_jobs(keywords="backend developer", location="india", experience="3", work_mode="hybrid")

    assert exc_info.type.__name__ == "ProviderAuthenticationError"
    assert "blocked automated access" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_naukri_provider_fetch_job_details_uses_current_summary_url():
    page = FakePage()
    page.selector_map = {
        "h1": FakeElement(text="Backend Developer"),
        ".jd-header-comp-name a": FakeElement(text="Example Corp"),
        ".job-desc": FakeElement(text="Build APIs and maintain services."),
        ".locWdth": FakeElement(text="Remote"),
        ".salWdth": FakeElement(text="12 LPA"),
        ".expWdth": FakeElement(text="3-5 Yrs"),
        ".employment-type": FakeElement(text="Full Time"),
        ".workplace-type": FakeElement(text="Hybrid"),
        ".job-post-day": FakeElement(text="Posted 3 days ago"),
    }
    page.selector_all_map = {
        ".responsibilities li": [FakeElement(text="Design APIs"), FakeElement(text="Ship features")],
        ".requirements li": [FakeElement(text="Python"), FakeElement(text="SQL")],
        ".preferred-skills li": [FakeElement(text="AWS")],
        "a[href]": [
            FakeElement(text="Apply Now", href="https://www.naukri.com/apply"),
            FakeElement(text="Company site", href="https://example.com"),
        ],
    }
    manager = FakeBrowserManager(page)
    provider = NaukriProvider(browser_manager=manager, search_base_url="https://www.naukri.com/jobs")

    details = await provider.fetch_job_details({"title": "Backend Developer", "company": "Example Corp", "location": "Remote", "url": "https://www.naukri.com/job-123"})

    assert details["title"] == "Backend Developer"
    assert details["company"] == "Example Corp"
    assert details["description"] == "Build APIs and maintain services."
    assert details["responsibilities"] == ["Design APIs", "Ship features"]
    assert details["requirements"] == ["Python", "SQL"]
    assert details["preferred_skills"] == ["AWS"]
    assert details["location"] == "Remote"
    assert details["salary"] == "12 LPA"
    assert details["experience"] == "3-5 Yrs"
    assert details["employment_type"] == "Full Time"
    assert details["workplace_type"] == "Hybrid"
    assert details["posted"] == "Posted 3 days ago"
    assert details["application_url"] == "https://www.naukri.com/apply"
    assert details["source"] == "naukri"
    assert manager.page.goto_calls[0][0] == "https://www.naukri.com/job-123"


@pytest.mark.asyncio
async def test_naukri_provider_fetch_jobs_deduplicates_equivalent_url_forms():
    duplicate_url = "https://www.naukri.com/job-listings-example-123"
    equivalent_url = "https://www.naukri.com/job-listings-example-123/?utm_source=search"
    unique_url = "https://www.naukri.com/job-listings-content-456"

    first_card = FakeElement(
        children={
            "a.title": FakeElement(text="Backend Developer", href=duplicate_url),
            "a.comp-name": FakeElement(text="Example Corp"),
            ".locWdth": FakeElement(text="Bengaluru"),
            ".expWdth": FakeElement(text="3-5 Yrs"),
            ".salWdth": FakeElement(text="10-15 LPA"),
            ".job-post-day": FakeElement(text="2 days ago"),
        }
    )
    second_card = FakeElement(
        children={
            "a.title": FakeElement(text="Backend Developer", href=equivalent_url),
            "a.comp-name": FakeElement(text="Example Corp"),
            ".locWdth": FakeElement(text="Bengaluru"),
            ".expWdth": FakeElement(text="3-5 Yrs"),
            ".salWdth": FakeElement(text="10-15 LPA"),
            ".job-post-day": FakeElement(text="2 days ago"),
        }
    )
    third_card = FakeElement(
        children={
            "a.title": FakeElement(text="Frontend Developer", href=unique_url),
            "a.comp-name": FakeElement(text="Example Labs"),
            ".locWdth": FakeElement(text="Remote"),
            ".expWdth": FakeElement(text="2-4 Yrs"),
            ".salWdth": FakeElement(text="12-18 LPA"),
            ".job-post-day": FakeElement(text="1 day ago"),
        }
    )

    page = FakePage()
    page.selector_all_map = {DEFAULT_SEARCH_SELECTORS: [first_card, second_card, third_card]}
    manager = FakeBrowserManager(page)
    provider = NaukriProvider(browser_manager=manager, search_base_url="https://www.naukri.com/jobs")

    jobs = await provider.fetch_jobs(keywords="software engineer")

    assert len(jobs) == 2
    assert jobs[0]["url"] in {duplicate_url, equivalent_url}
    assert jobs[1]["url"] == unique_url
    assert [job["title"] for job in jobs] == ["Backend Developer", "Frontend Developer"]


@pytest.mark.asyncio
async def test_naukri_provider_fetch_jobs_assigns_source_id_to_current_card():
    current_id = "120826935274"
    current_url = "https://www.naukri.com/job-listings-software-engineer-capgemini-bengaluru-120826935274"
    different_id = "130826500855"
    different_url = "https://www.naukri.com/job-listings-software-engineer-cisco-bengaluru-130826500855"

    first_card = FakeElement(
        children={
            "a.title": FakeElement(text="Software Engineer", href=current_url),
            "a.comp-name": FakeElement(text="Capgemini"),
            ".locWdth": FakeElement(text="Bengaluru"),
            ".expWdth": FakeElement(text="3-5 Yrs"),
            ".salWdth": FakeElement(text="10-15 LPA"),
            ".job-post-day": FakeElement(text="2 days ago"),
        },
    )
    first_card._job_id = current_id
    first_card.get_attribute = lambda attribute: current_id if attribute in {"data-job-id", "id", "data-id"} else None

    second_card = FakeElement(
        children={
            "a.title": FakeElement(text="Software Engineer", href=different_url),
            "a.comp-name": FakeElement(text="Cisco"),
            ".locWdth": FakeElement(text="Bengaluru"),
            ".expWdth": FakeElement(text="3-5 Yrs"),
            ".salWdth": FakeElement(text="10-15 LPA"),
            ".job-post-day": FakeElement(text="2 days ago"),
        }
    )
    second_card._job_id = different_id
    second_card.get_attribute = lambda attribute: different_id if attribute in {"data-job-id", "id", "data-id"} else None

    page = FakePage()
    page.selector_all_map = {DEFAULT_SEARCH_SELECTORS: [first_card, second_card]}
    manager = FakeBrowserManager(page)
    provider = NaukriProvider(browser_manager=manager, search_base_url="https://www.naukri.com/jobs")

    jobs = await provider.fetch_jobs(keywords="software engineer")

    assert len(jobs) == 2
    assert jobs[0]["source_id"] == current_id
    assert jobs[1]["source_id"] == different_id
    assert jobs[0]["url"] == current_url
    assert jobs[1]["url"] == different_url


@pytest.mark.asyncio
async def test_naukri_provider_fetch_jobs_preserves_order_for_distinct_jobs():
    first_url = "https://www.naukri.com/job-listings-one"
    second_url = "https://www.naukri.com/job-listings-two"
    third_url = "https://www.naukri.com/job-listings-three"

    cards = [
        FakeElement(
            children={
                "a.title": FakeElement(text="Job One", href=first_url),
                "a.comp-name": FakeElement(text="Org One"),
                ".locWdth": FakeElement(text="Pune"),
                ".expWdth": FakeElement(text="2-4 Yrs"),
                ".salWdth": FakeElement(text="8-12 LPA"),
                ".job-post-day": FakeElement(text="Today"),
            }
        ),
        FakeElement(
            children={
                "a.title": FakeElement(text="Job Two", href=second_url),
                "a.comp-name": FakeElement(text="Org Two"),
                ".locWdth": FakeElement(text="Bengaluru"),
                ".expWdth": FakeElement(text="3-5 Yrs"),
                ".salWdth": FakeElement(text="10-15 LPA"),
                ".job-post-day": FakeElement(text="2 days ago"),
            }
        ),
        FakeElement(
            children={
                "a.title": FakeElement(text="Job Three", href=third_url),
                "a.comp-name": FakeElement(text="Org Three"),
                ".locWdth": FakeElement(text="Hyderabad"),
                ".expWdth": FakeElement(text="1-3 Yrs"),
                ".salWdth": FakeElement(text="6-9 LPA"),
                ".job-post-day": FakeElement(text="3 days ago"),
            }
        ),
    ]

    page = FakePage()
    page.selector_all_map = {DEFAULT_SEARCH_SELECTORS: cards}
    manager = FakeBrowserManager(page)
    provider = NaukriProvider(browser_manager=manager, search_base_url="https://www.naukri.com/jobs")

    jobs = await provider.fetch_jobs(keywords="engineer")

    assert [job["url"] for job in jobs] == [first_url, second_url, third_url]


@pytest.mark.asyncio
async def test_naukri_provider_fetch_job_details_uses_distinct_summary_targets():
    manager = FakeBrowserManager()
    provider = NaukriProvider(browser_manager=manager, search_base_url="https://www.naukri.com/jobs")

    first_page = await provider.browser_manager.new_page()
    second_page = await provider.browser_manager.new_page()

    first_summary = {"title": "Backend Developer", "company": "Example Corp", "url": "https://www.naukri.com/job-123"}
    second_summary = {"title": "Frontend Developer", "company": "Example Labs", "url": "https://www.naukri.com/job-456"}

    await provider._open_url(first_page, first_summary["url"])
    await provider._open_url(second_page, second_summary["url"])

    assert first_page.goto_calls[0][0] == "https://www.naukri.com/job-123"
    assert second_page.goto_calls[0][0] == "https://www.naukri.com/job-456"
    assert first_page.goto_calls[0][0] != second_page.goto_calls[0][0]
