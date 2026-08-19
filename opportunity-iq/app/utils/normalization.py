"""Shared normalization helpers used across ingestion and validation layers."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Any


def ensure_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return value


def normalize_url(value: Any) -> Any:
    if value is None:
        return None
    if not isinstance(value, str):
        return value

    trimmed = value.strip()
    if not trimmed:
        return None

    if trimmed.startswith("http://") or trimmed.startswith("https://"):
        return trimmed

    return f"https://{trimmed}"


def normalize_url_map(value: Any) -> Any:
    if value is None or not isinstance(value, dict):
        return value

    normalized = deepcopy(value)
    for key, url_value in list(normalized.items()):
        normalized_url = normalize_url(url_value)
        if normalized_url is None:
            normalized.pop(key, None)
        else:
            normalized[key] = normalized_url
    return normalized


def normalize_date_string(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        return value

    trimmed = value.strip()
    if not trimmed:
        return None

    if trimmed.startswith("http://") or trimmed.startswith("https://"):
        return trimmed

    return trimmed
