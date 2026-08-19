"""Focused tests for the development full-pipeline verifier CLI."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.ingestion.naukri import NaukriProvider
from scripts.verify_full_pipeline import (
    _build_scheduler,
    _parse_args,
    _run_verification,
)


@pytest.mark.parametrize(
    ("argv", "expected_keywords", "expected_location"),
    [
        ([], None, None),
        (["--keywords", "software engineer fresher"], "software engineer fresher", None),
        (["--location", "bengaluru"], None, "bengaluru"),
        (
            [
                "--keywords",
                "Graduate Engineer Trainee",
                "--location",
                "bengaluru",
            ],
            "Graduate Engineer Trainee",
            "bengaluru",
        ),
        (["--keywords", "", "--location", "   "], None, None),
        (
            ["--keywords", "  Graduate Engineer Trainee  ", "--location", "  pune  "],
            "Graduate Engineer Trainee",
            "pune",
        ),
    ],
)
def test_cli_values_are_optional_trimmed_and_blank_safe(
    argv,
    expected_keywords,
    expected_location,
):
    args = _parse_args(argv)

    assert args.keywords == expected_keywords
    assert args.location == expected_location


@pytest.mark.parametrize(
    ("keywords", "location"),
    [
        (None, None),
        ("software engineer fresher", None),
        (None, "bengaluru"),
        ("software engineer fresher", "bengaluru"),
    ],
)
def test_scheduler_provider_factory_forwards_search_values(keywords, location):
    scheduler = MagicMock()
    with patch(
        "scripts.verify_full_pipeline.NaukriProvider"
    ) as provider_class, patch(
        "scripts.verify_full_pipeline._create_evaluation_pipeline",
        return_value=MagicMock(),
    ), patch(
        "scripts.verify_full_pipeline._build_candidate_factory",
        return_value=MagicMock(),
    ), patch(
        "scripts.verify_full_pipeline.ScheduledIngestionScheduler",
        return_value=scheduler,
    ) as scheduler_class:
        result = _build_scheduler(keywords=keywords, location=location)
        provider_factory = scheduler_class.call_args.kwargs["provider_factory"]
        provider_factory()

    assert result is scheduler
    provider_class.assert_called_once_with(
        keywords=keywords,
        location=location,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("keywords", "location"),
    [(None, None), ("software engineer fresher", "bengaluru")],
)
async def test_provider_constructor_search_defaults_reach_fetch_without_browser_io(
    keywords,
    location,
):
    browser_manager = MagicMock()
    browser_manager.get_page = AsyncMock(return_value=MagicMock())
    browser_manager.ensure_authenticated = AsyncMock()
    browser_manager.navigation_timeout_ms = 1000
    provider = NaukriProvider(
        browser_manager=browser_manager,
        keywords=keywords,
        location=location,
    )
    provider._build_search_url = MagicMock(return_value="https://www.naukri.com/jobs")
    provider._open_url = AsyncMock()
    provider._wait_for_results = AsyncMock()
    provider._scroll_results = AsyncMock()
    provider._extract_job_summaries = AsyncMock(return_value=[])

    result = await provider.fetch_jobs()

    assert result == []
    provider._build_search_url.assert_called_once_with(
        keywords=keywords,
        location=location,
        experience=None,
        work_mode=None,
    )


def test_parsing_arguments_has_no_external_side_effects():
    with patch(
        "scripts.verify_full_pipeline.NaukriProvider"
    ) as provider_class, patch(
        "scripts.verify_full_pipeline.ScheduledIngestionScheduler"
    ) as scheduler_class, patch(
        "scripts.verify_full_pipeline._create_evaluation_pipeline"
    ) as evaluation_builder, patch(
        "scripts.verify_full_pipeline._build_candidate_factory"
    ) as candidate_builder:
        args = _parse_args(
            ["--keywords", "software engineer fresher", "--location", "bengaluru"]
        )

    assert args.keywords == "software engineer fresher"
    assert args.location == "bengaluru"
    provider_class.assert_not_called()
    scheduler_class.assert_not_called()
    evaluation_builder.assert_not_called()
    candidate_builder.assert_not_called()


@pytest.mark.asyncio
async def test_run_prints_safe_search_diagnostics(capsys):
    scheduler = MagicMock()
    scheduler.run_once = AsyncMock(return_value=True)
    with patch(
        "scripts.verify_full_pipeline._build_scheduler",
        return_value=scheduler,
    ) as scheduler_builder:
        result = await _run_verification(
            keywords="software engineer fresher",
            location="bengaluru",
        )

    assert result is True
    scheduler_builder.assert_called_once_with(
        keywords="software engineer fresher",
        location="bengaluru",
    )
    output = capsys.readouterr().out
    assert "search_keywords: software engineer fresher" in output
    assert "search_location: bengaluru" in output
