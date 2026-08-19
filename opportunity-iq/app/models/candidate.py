"""
Candidate Domain Models for Opportunity IQ.
Pydantic v2 schemas representing candidate profiles, personal info, experience,
education, projects, skills, certifications, and career preferences.
"""

from datetime import date
from enum import Enum
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field, EmailStr, HttpUrl, ConfigDict, field_validator


class WorkAuthorizationStatus(str, Enum):
    """Work authorization status enum."""
    CITIZEN = "citizen"
    PERMANENT_RESIDENT = "permanent_resident"
    WORK_VISA = "work_visa"
    STUDENT_VISA = "student_visa"
    REQUIRES_SPONSORSHIP = "requires_sponsorship"
    OTHER = "other"


class EmploymentType(str, Enum):
    """Employment type enum."""
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    INTERNSHIP = "internship"
    FREELANCE = "freelance"


class ProficiencyLevel(str, Enum):
    """Skill proficiency levels."""
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"
    EXPERT = "expert"


class WorkAuthorization(BaseModel):
    """Candidate work authorization and visa sponsorship details."""

    model_config = ConfigDict(extra="ignore")

    status: Optional[WorkAuthorizationStatus] = Field(
        default=None, description="Current work authorization status"
    )
    requires_sponsorship: Optional[bool] = Field(
        default=None,
        description="Whether candidate requires visa sponsorship now or in the future",
    )
    visa_type: Optional[str] = Field(
        default=None, description="Specific visa type if applicable (e.g., H-1B, OPT, TN)"
    )
    authorized_countries: List[str] = Field(
        default_factory=list,
        description="List of ISO country codes where candidate is authorized to work",
    )


class Links(BaseModel):
    """Online presence, portfolio, and social links."""

    model_config = ConfigDict(extra="ignore")

    github_url: Optional[HttpUrl] = Field(default=None, description="GitHub profile URL")
    linkedin_url: Optional[HttpUrl] = Field(default=None, description="LinkedIn profile URL")
    portfolio_url: Optional[HttpUrl] = Field(
        default=None, description="Personal website or portfolio URL"
    )
    twitter_url: Optional[HttpUrl] = Field(default=None, description="Twitter / X profile URL")
    custom_links: Dict[str, HttpUrl] = Field(
        default_factory=dict,
        description="Additional custom links (e.g., Blog, Google Scholar, Kaggle)",
    )


class PersonalInformation(BaseModel):
    """Candidate personal information and contact details."""

    model_config = ConfigDict(extra="ignore")

    full_name: str = Field(..., min_length=1, description="Candidate full legal name")
    email: EmailStr = Field(..., description="Primary contact email address")
    phone: Optional[str] = Field(default=None, description="Contact phone number")
    location: str = Field(
        ..., description="Current primary location (e.g., 'San Francisco, CA')"
    )
    headline: Optional[str] = Field(
        default=None,
        description="Professional title or headline (e.g., 'Senior Staff AI Engineer')",
    )
    summary: Optional[str] = Field(
        default=None, description="Professional bio or executive summary statement"
    )
    links: Links = Field(default_factory=Links, description="Candidate online profiles")
    work_authorization: Optional[WorkAuthorization] = Field(
        default=None, description="Work authorization details"
    )
    security_clearance: Optional[str] = Field(
        default=None, description="Security clearance status if applicable"
    )


class Education(BaseModel):
    """Educational background entry."""

    model_config = ConfigDict(extra="ignore")

    institution: str = Field(..., description="College or university name")
    degree: str = Field(..., description="Degree earned or pursued (e.g., 'B.S.', 'Ph.D.')")
    field_of_study: str = Field(..., description="Major or specialization (e.g., 'Computer Science')")
    location: Optional[str] = Field(default=None, description="Institution location")
    start_date: Optional[date] = Field(default=None, description="Program start date")
    end_date: Optional[date] = Field(
        default=None, description="Graduation date or expected completion date"
    )
    gpa: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=10.0,
        description="Grade point average or CGPA if included",
    )
    honors: List[str] = Field(
        default_factory=list,
        description="Academic achievements or honors (e.g., 'Summa Cum Laude')",
    )


class Experience(BaseModel):
    """Professional work experience entry."""

    model_config = ConfigDict(extra="ignore")

    company: str = Field(..., description="Employer / Company name")
    title: str = Field(..., description="Job title / Role")
    location: Optional[str] = Field(
        default=None, description="Job location or 'Remote'"
    )
    employment_type: Optional[EmploymentType] = Field(
        default=None, description="Type of employment contract"
    )
    is_current: bool = Field(
        default=False, description="Flag indicating if this is candidate's current role"
    )
    start_date: date = Field(..., description="Employment start date")
    end_date: Optional[date] = Field(
        default=None, description="Employment end date (None if current)"
    )
    responsibilities: List[str] = Field(
        default_factory=list, description="Core responsibilities and duties"
    )
    key_achievements: List[str] = Field(
        default_factory=list,
        description="Quantifiable achievements and impact bullet points",
    )
    technologies_used: List[str] = Field(
        default_factory=list,
        description="Tech stack, tools, and frameworks used in this role",
    )

    @field_validator("end_date")
    @classmethod
    def validate_end_date(cls, v: Optional[date], info: Any) -> Optional[date]:
        """Ensure end_date is set if not current role, or validate timeline logical consistency."""
        is_current = info.data.get("is_current", False)
        if is_current and v is not None:
            raise ValueError("Current roles cannot have an end_date specified")
        return v


class Project(BaseModel):
    """Technical or personal project portfolio entry."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(..., description="Project title")
    description: Optional[str] = Field(
        default=None, description="High-level description of project purpose"
    )
    role: Optional[str] = Field(
        default=None, description="Candidate role in project (e.g., 'Lead Author')"
    )
    url: Optional[HttpUrl] = Field(default=None, description="Live project demo URL")
    repository_url: Optional[HttpUrl] = Field(
        default=None, description="Source code repository URL"
    )
    technologies_used: List[str] = Field(
        default_factory=list, description="Libraries, tools, and languages utilized"
    )
    highlights: List[str] = Field(
        default_factory=list, description="Notable features, metrics, or milestones"
    )
    start_date: Optional[date] = Field(default=None, description="Project start date")
    end_date: Optional[date] = Field(default=None, description="Project completion date")


class Certification(BaseModel):
    """Professional certification or licensure."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(..., description="Certification title (e.g., 'AWS Solutions Architect')")
    issuing_organization: Optional[str] = Field(
        default=None, description="Organization issuing certification"
    )
    issue_date: Optional[date] = Field(
        default=None, description="Date credential was granted"
    )
    expiration_date: Optional[date] = Field(
        default=None, description="Expiration date if credential expires"
    )
    credential_id: Optional[str] = Field(default=None, description="Credential ID or badge number")
    credential_url: Optional[HttpUrl] = Field(
        default=None, description="Verification badge URL"
    )


class Skill(BaseModel):
    """Individual candidate skill declaration with proficiency and experience depth."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(..., description="Skill or technology name (e.g., 'Python')")
    category: Optional[str] = Field(
        default=None,
        description="Skill taxonomy category (e.g., 'Languages', 'Databases', 'Cloud')",
    )
    proficiency: Optional[ProficiencyLevel] = Field(
        default=None, description="Self-assessed or evaluated level"
    )
    years_experience: Optional[float] = Field(
        default=None, ge=0.0, description="Estimated years of practical experience"
    )


class SalaryExpectation(BaseModel):
    """Target compensation preferences."""

    model_config = ConfigDict(extra="ignore")

    min_target: Optional[float] = Field(
        default=None, ge=0.0, description="Minimum acceptable annual base salary"
    )
    desired_target: Optional[float] = Field(
        default=None, ge=0.0, description="Desired annual base salary"
    )
    currency: str = Field(default="USD", description="Currency code (e.g., USD, EUR)")


class CandidateProfile(BaseModel):
    """
    Master Candidate Profile domain model unifying all candidate background details,
    experience, preferences, and structured resume representations.
    """

    model_config = ConfigDict(extra="ignore")

    candidate_id: str = Field(..., description="Unique immutable candidate UUID")
    personal_info: PersonalInformation = Field(..., description="Candidate contact info")
    education: List[Education] = Field(
        default_factory=list, description="Educational background"
    )
    experience: List[Experience] = Field(
        default_factory=list, description="Work history"
    )
    projects: List[Project] = Field(
        default_factory=list, description="Project portfolio entries"
    )
    skills: List[Skill] = Field(
        default_factory=list, description="Technical and soft skills inventory"
    )
    certifications: List[Certification] = Field(
        default_factory=list, description="Certifications and credentials"
    )
    preferred_roles: List[str] = Field(
        default_factory=list,
        description="Target job titles (e.g., ['Senior AI Engineer', 'Backend Staff Engineer'])",
    )
    preferred_locations: List[str] = Field(
        default_factory=list,
        description="Target employment regions or 'Remote'",
    )
    salary_expectation: Optional[SalaryExpectation] = Field(
        default=None, description="Target compensation preferences"
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict, description="Arbitrary metadata for platform extensions"
    )
