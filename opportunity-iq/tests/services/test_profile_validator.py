"""
Tests for candidate profile normalization and validation.
"""

from datetime import date

from app.services.profile_validator import _normalize_url, validate_candidate_profile


def test_validate_candidate_profile_normalizes_realistic_resume_data():
    payload = {
        "personal_info": {
            "full_name": "Asha Patel",
            "email": "asha@example.com",
            "phone": "+1-555-0100",
            "location": "Toronto, Canada",
            "headline": "Software Engineer",
            "summary": None,
            "links": {
                "github_url": None,
                "linkedin_url": None,
                "portfolio_url": None,
                "twitter_url": None,
                "custom_links": None,
            },
            "work_authorization": None,
            "security_clearance": None,
        },
        "education": [
            {
                "institution": "University of Toronto",
                "degree": "Bachelor of Applied Science",
                "field_of_study": "Computer Engineering",
                "location": "Toronto, Canada",
                "start_date": "2018-09",
                "end_date": "2022-05",
                "gpa": 8.7,
                "honors": None,
            }
        ],
        "experience": [
            {
                "company": "Example Labs",
                "title": "Backend Engineer",
                "location": "Remote",
                "employment_type": None,
                "is_current": True,
                "start_date": "2022-06",
                "end_date": None,
                "responsibilities": None,
                "key_achievements": None,
                "technologies_used": None,
            }
        ],
        "projects": [
            {
                "name": "Portfolio API",
                "description": None,
                "role": None,
                "url": None,
                "repository_url": None,
                "technologies_used": None,
                "highlights": None,
                "start_date": "2023-01",
                "end_date": None,
            }
        ],
        "skills": [
            {
                "name": "Python",
                "category": None,
                "proficiency": None,
                "years_experience": None,
            }
        ],
        "certifications": [
            {
                "name": "AWS Certified Developer Associate",
                "issuing_organization": None,
                "issue_date": "2021-11",
                "expiration_date": None,
                "credential_id": None,
                "credential_url": None,
            }
        ],
        "preferred_roles": None,
        "preferred_locations": None,
        "salary_expectation": None,
        "metadata": None,
    }

    profile = validate_candidate_profile(payload)

    assert profile.candidate_id
    assert profile.personal_info.work_authorization is None
    assert profile.personal_info.links.custom_links == {}
    assert profile.education[0].start_date == date(2018, 9, 1)
    assert profile.education[0].end_date == date(2022, 5, 1)
    assert profile.education[0].gpa == 8.7
    assert profile.experience[0].start_date == date(2022, 6, 1)
    assert profile.experience[0].responsibilities == []
    assert profile.projects[0].description is None
    assert profile.projects[0].start_date == date(2023, 1, 1)
    assert profile.skills[0].proficiency is None
    assert profile.certifications[0].issuing_organization is None
    assert profile.certifications[0].issue_date == date(2021, 11, 1)
    assert profile.preferred_roles == []
    assert profile.preferred_locations == []
    assert profile.metadata == {}


def test_validate_candidate_profile_accepts_ten_point_cgpa():
    payload = {
        "candidate_id": "",
        "personal_info": {
            "full_name": "Rohan Iyer",
            "email": "rohan@example.com",
            "location": "Bengaluru, India",
            "work_authorization": None,
        },
        "education": [
            {
                "institution": "Indian Institute of Technology",
                "degree": "B.Tech",
                "field_of_study": "Computer Science",
                "gpa": 9.1,
                "honors": [],
            }
        ],
        "experience": [
            {
                "company": "Acme",
                "title": "Engineer",
                "is_current": False,
                "start_date": "2021-07",
                "end_date": "2024-03",
            }
        ],
        "projects": [],
        "skills": [],
        "certifications": [],
    }

    profile = validate_candidate_profile(payload)

    assert profile.candidate_id
    assert profile.education[0].gpa == 9.1
    assert profile.experience[0].start_date == date(2021, 7, 1)
    assert profile.experience[0].end_date == date(2024, 3, 1)


def test_validate_candidate_profile_normalizes_resume_urls():
    payload = {
        "personal_info": {
            "full_name": "Maya Chen",
            "email": "maya@example.com",
            "location": "Singapore",
            "links": {
                "github_url": "github.com/maya",
                "linkedin_url": "linkedin.com/in/maya",
                "portfolio_url": "www.maya.dev",
                "twitter_url": "https://x.com/maya",
                "custom_links": {
                    "blog": "www.mayablog.com",
                    "docs": None,
                    "empty": "",
                },
            },
            "work_authorization": None,
        },
        "education": [],
        "experience": [],
        "projects": [
            {
                "name": "Open Source Toolkit",
                "description": "Toolkit for developer workflows.",
                "url": "github.com/maya/toolkit",
                "repository_url": "www.site.com/toolkit",
            }
        ],
        "skills": [],
        "certifications": [
            {
                "name": "Platform Certificate",
                "issuing_organization": None,
                "issue_date": None,
                "expiration_date": None,
                "credential_url": "linkedin.com/in/maya/cert",
            }
        ],
    }

    profile = validate_candidate_profile(payload)

    assert str(profile.personal_info.links.github_url) == "https://github.com/maya"
    assert str(profile.personal_info.links.linkedin_url) == "https://linkedin.com/in/maya"
    assert str(profile.personal_info.links.portfolio_url) == "https://www.maya.dev/"
    assert str(profile.personal_info.links.twitter_url) == "https://x.com/maya"
    assert str(profile.personal_info.links.custom_links["blog"]) == "https://www.mayablog.com/"
    assert "docs" not in profile.personal_info.links.custom_links
    assert "empty" not in profile.personal_info.links.custom_links
    assert str(profile.projects[0].url) == "https://github.com/maya/toolkit"
    assert str(profile.projects[0].repository_url) == "https://www.site.com/toolkit"
    assert str(profile.certifications[0].credential_url) == "https://linkedin.com/in/maya/cert"


def test_normalize_url_handles_common_resume_formats():
    assert _normalize_url("github.com/user") == "https://github.com/user"
    assert _normalize_url("linkedin.com/in/user") == "https://linkedin.com/in/user"
    assert _normalize_url("www.site.com") == "https://www.site.com"
    assert _normalize_url("https://already.valid/url") == "https://already.valid/url"
    assert _normalize_url(None) is None
    assert _normalize_url("") is None
