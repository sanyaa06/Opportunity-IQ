"""
Tests for Greenhouse, Lever, and LinkedIn ingestion adapters.
"""

import pytest
from app.ingestion.greenhouse import GreenhouseAdapter
from app.ingestion.lever import LeverAdapter
from app.ingestion.linkedin import LinkedInAdapter


@pytest.mark.asyncio
async def test_greenhouse_adapter():
    adapter = GreenhouseAdapter()
    job = await adapter.fetch_job("12345")
    assert job["source"] == "greenhouse"
    assert job["job_id"] == "12345"


@pytest.mark.asyncio
async def test_lever_adapter():
    adapter = LeverAdapter()
    job = await adapter.fetch_job("abcde")
    assert job["source"] == "lever"


@pytest.mark.asyncio
async def test_linkedin_adapter():
    adapter = LinkedInAdapter()
    job = await adapter.fetch_job("https://linkedin.com/jobs/view/123456")
    assert job["source"] == "linkedin"
