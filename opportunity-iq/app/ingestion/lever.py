"""
Lever Ingestion Adapter Stub.
Fetches and parses job postings hosted on Lever postings pages.
"""

from typing import Dict, Any, Optional


class LeverAdapter:
    """Ingestion adapter for Lever job postings."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key

    async def fetch_job(self, posting_id: str) -> Dict[str, Any]:
        """
        Stub method to fetch a job posting from Lever.
        Will parse job title, commitment, workplace type, and detailed lists of expectations.
        """
        return {
            "source": "lever",
            "job_id": posting_id,
            "title": "Senior AI Engineer (Lever Stub)",
            "company": "TechScale Inc",
            "location": "San Francisco, CA / Remote",
            "description": "Raw Lever job description placeholder.",
            "requirements": [],
        }
