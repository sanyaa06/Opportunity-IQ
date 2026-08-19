"""
Greenhouse Ingestion Adapter Stub.
Fetches and standardizes job postings from Greenhouse API / public job boards.
"""

from typing import Dict, Any, Optional


class GreenhouseAdapter:
    """Ingestion adapter for Greenhouse job postings."""

    def __init__(self, board_token: Optional[str] = None):
        self.board_token = board_token

    async def fetch_job(self, job_id: str) -> Dict[str, Any]:
        """
        Stub method to fetch a job posting from Greenhouse.
        Will parse job title, department, location, raw description HTML/text, and metadata.
        """
        return {
            "source": "greenhouse",
            "job_id": job_id,
            "title": "Software Engineer (Greenhouse Stub)",
            "company": "Example Corp",
            "location": "Remote",
            "description": "Raw description content placeholder.",
            "requirements": [],
        }
