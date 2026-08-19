"""
LinkedIn Ingestion Adapter Stub.
Parses job details from LinkedIn URL inputs or exported job description text.
"""

from typing import Dict, Any, Optional


class LinkedInAdapter:
    """Ingestion adapter for LinkedIn job listings."""

    def __init__(self, session_cookie: Optional[str] = None):
        self.session_cookie = session_cookie

    async def fetch_job(self, linkedin_url: str) -> Dict[str, Any]:
        """
        Stub method to extract job content from LinkedIn job posting URL or raw payload.
        """
        return {
            "source": "linkedin",
            "url": linkedin_url,
            "title": "Lead Machine Learning Engineer (LinkedIn Stub)",
            "company": "Innovation Labs",
            "location": "Hybrid - New York, NY",
            "description": "Raw LinkedIn text content placeholder.",
            "requirements": [],
        }
