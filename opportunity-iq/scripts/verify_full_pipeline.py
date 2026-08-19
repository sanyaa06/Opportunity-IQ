"""Development-only one-shot verification of the production OpportunityIQ pipeline."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import Sequence

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ["BROWSER_HEADLESS"] = "false"
os.environ["BROWSER_USER_DATA_DIR"] = "data/browser_profile"

logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
logger = logging.getLogger(__name__)

from app.ingestion.naukri import NaukriProvider
from app.main import _build_candidate_factory, _create_evaluation_pipeline
from app.services.scheduler import ScheduledIngestionScheduler


def _normalize_search_value(value: str) -> str | None:
    """Trim a CLI search value and convert blank input to no override."""
    normalized = value.strip()
    return normalized or None


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse optional development-only Naukri search overrides."""
    parser = argparse.ArgumentParser(
        description="Run one full development verification pipeline pass."
    )
    parser.add_argument(
        "--keywords",
        type=_normalize_search_value,
        default=None,
        help="Optional Naukri keyword search override.",
    )
    parser.add_argument(
        "--location",
        type=_normalize_search_value,
        default=None,
        help="Optional Naukri location search override.",
    )
    return parser.parse_args(argv)


def _build_scheduler(
    *,
    keywords: str | None = None,
    location: str | None = None,
) -> ScheduledIngestionScheduler:
    """Construct the production scheduler using the app's existing dependency builders."""
    return ScheduledIngestionScheduler(
        provider_factory=lambda: NaukriProvider(
            keywords=keywords,
            location=location,
        ),
        evaluation_pipeline=_create_evaluation_pipeline(),
        candidate_factory=_build_candidate_factory(),
        provider_name="naukri",
        enabled=True,
    )


async def _run_verification(
    *,
    keywords: str | None = None,
    location: str | None = None,
) -> bool:
    """Run the real one-shot ingestion and evaluation flow exactly once."""
    print(f"search_keywords: {keywords or 'default'}")
    print(f"search_location: {location or 'default'}")
    print("verification started")
    scheduler = _build_scheduler(keywords=keywords, location=location)
    result = await scheduler.run_once()
    print(f"run_once result: {result}")
    print("verification completed")
    return result


def main(argv: Sequence[str] | None = None) -> None:
    """Parse development search options and run one verification pass."""
    args = _parse_args(argv)
    try:
        asyncio.run(
            _run_verification(
                keywords=args.keywords,
                location=args.location,
            )
        )
    except Exception as exc:  # pragma: no cover - script boundary guard
        print(f"exception: {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
