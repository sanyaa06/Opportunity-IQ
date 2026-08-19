"""
Data Models Subpackage for Opportunity IQ.
Defines Pydantic v2 schemas for candidates, job postings, and multi-agent evaluation reports.
"""

from app.models.candidate import (
    CandidateProfile,
    PersonalInformation,
    Education,
    Experience,
    Project,
    Certification,
    Skill,
    WorkAuthorization,
    Links,
    SalaryExpectation,
    WorkAuthorizationStatus,
    EmploymentType,
    ProficiencyLevel,
)
from app.models.job import (
    JobPosting,
    SalaryRange,
    WorkplaceType,
    ATSSourceInfo,
    ATSSourcePlatform,
    JobRequirement,
    SalaryPeriod,
)
from app.models.evaluation import (
    EvaluationReport,
    EligibilityResult,
    FitResult,
    PriorityResult,
    ConstraintEvaluation,
    FitCategoryScore,
    PriorityTier,
    ConstraintSeverity,
    AgentExecutionMeta,
)

__all__ = [
    # Candidate Models
    "CandidateProfile",
    "PersonalInformation",
    "Education",
    "Experience",
    "Project",
    "Certification",
    "Skill",
    "WorkAuthorization",
    "Links",
    "SalaryExpectation",
    "WorkAuthorizationStatus",
    "EmploymentType",
    "ProficiencyLevel",
    # Job Models
    "JobPosting",
    "SalaryRange",
    "WorkplaceType",
    "ATSSourceInfo",
    "ATSSourcePlatform",
    "JobRequirement",
    "SalaryPeriod",
    # Evaluation Models
    "EvaluationReport",
    "EligibilityResult",
    "FitResult",
    "PriorityResult",
    "ConstraintEvaluation",
    "FitCategoryScore",
    "PriorityTier",
    "ConstraintSeverity",
    "AgentExecutionMeta",
]
