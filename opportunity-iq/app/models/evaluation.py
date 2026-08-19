"""
Multi-Agent Evaluation Domain Models for Opportunity IQ.
Pydantic v2 schemas representing combined evaluation outputs from Eligibility, Fit, and Priority
AI Agents assessing a candidate profile against a normalized job posting.

Design Principle:
The Evaluation domain focuses strictly on answering: "Should this candidate spend time applying to this job?"
It contains evaluation metrics, overall application decisions, supporting evidence, and execution telemetry,
while excluding application content generation (e.g., tailored resumes, cover letter talking points).
"""

from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field, ConfigDict, field_validator


class ConstraintSeverity(str, Enum):
    """Severity classification for constraint checks."""
    BLOCKER = "blocker"
    WARNING = "warning"
    INFO = "info"


class PriorityTier(str, Enum):
    """Application recommendation priority tiers indicating effort level to invest."""
    P0 = "P0"  # Highest priority. Apply immediately.
    P1 = "P1"  # Strong opportunity.
    P2 = "P2"  # Worth applying if time permits.
    P3 = "P3"  # Stretch opportunity.
    SKIP = "SKIP"  # Strategically not worth pursuing due to hard blockers or poor alignment.


class ConstraintEvaluation(BaseModel):
    """Evaluation result for an individual hard job prerequisite constraint."""

    model_config = ConfigDict(extra="ignore")

    criterion_name: str = Field(
        ..., description="Constraint parameter (e.g., 'Work Authorization', 'Years Experience')"
    )
    required_value: str = Field(
        ..., description="Requirement specified in job posting"
    )
    candidate_value: str = Field(
        ..., description="Extracted candidate value"
    )
    passed: bool = Field(
        ..., description="True if constraint is satisfied"
    )
    severity: ConstraintSeverity = Field(
        default=ConstraintSeverity.BLOCKER,
        description="Severity level if constraint fails"
    )
    notes: Optional[str] = Field(
        default=None, description="Detailed explanation of failure or pass condition"
    )


class EligibilityResult(BaseModel):
    """Combined output of the Baseline Eligibility AI Agent."""

    model_config = ConfigDict(extra="ignore")

    is_eligible: bool = Field(
        ..., description="Overall baseline eligibility determination"
    )
    pass_rate: float = Field(
        ..., ge=0.0, le=1.0, description="Proportion of evaluated constraints passed (0.0 to 1.0)"
    )
    evaluated_constraints: List[ConstraintEvaluation] = Field(
        default_factory=list, description="Breakdown of all evaluated hard constraints"
    )
    failed_constraints: List[ConstraintEvaluation] = Field(
        default_factory=list, description="Subset of failed constraints"
    )
    reasoning_summary: str = Field(
        ..., description="Executive summary reasoning from the Eligibility Agent"
    )


class AlignmentDimension(BaseModel):
    """Qualitative assessment and supporting evidence for a specific alignment dimension."""

    model_config = ConfigDict(extra="ignore")

    dimension_name: str = Field(
        ..., description="Name of the alignment dimension (e.g., 'Technical Alignment', 'Experience Alignment', 'Project Relevance', 'Domain Familiarity')"
    )
    qualitative_assessment: str = Field(
        ..., description="Qualitative assessment of candidate alignment for this dimension"
    )
    supporting_evidence: List[str] = Field(
        default_factory=list,
        description="Generalized supporting evidence retrieved from CandidateProfile, JobPosting, SQL, Qdrant, or MCP tools",
    )


# Backward compatibility alias for previous FitCategoryScore references
FitCategoryScore = AlignmentDimension


class FitResult(BaseModel):
    """
    Combined qualitative output of the Qualitative Alignment Fit AI Agent.

    Represents qualitative analysis across multiple independent dimensions without
    producing aggregate scores, fit percentages, recommendation tiers, or application decisions.
    """

    model_config = ConfigDict(extra="ignore")

    technical_alignment: Optional[AlignmentDimension] = Field(
        default=None,
        description="Qualitative assessment and evidence of technical skills and stack alignment",
    )
    experience_alignment: Optional[AlignmentDimension] = Field(
        default=None,
        description="Qualitative assessment and evidence of career progression, scope, and experience alignment",
    )
    project_relevance: Optional[AlignmentDimension] = Field(
        default=None,
        description="Qualitative assessment and evidence of relevant projects and portfolio work",
    )
    domain_familiarity: Optional[AlignmentDimension] = Field(
        default=None,
        description="Qualitative assessment and evidence of industry domain knowledge and vertical familiarity",
    )
    transferable_strengths: List[str] = Field(
        default_factory=list,
        description="Explicit transferable strengths (e.g., 'backend API experience', 'distributed optimization', 'AI infrastructure')",
    )
    identified_gaps: List[str] = Field(
        default_factory=list,
        description="Missing or weaker areas identified (e.g., 'Kubernetes', 'GraphQL') without implying application block",
    )
    supporting_evidence: List[str] = Field(
        default_factory=list,
        description="Generalized supporting evidence consolidated across retrieval sources (CandidateProfile, JobPosting, SQL, Qdrant, MCP tools)",
    )
    reasoning_summary: str = Field(
        ..., description="Executive qualitative summary reasoning from the Fit Agent"
    )


class PriorityResult(BaseModel):
    """
    Decision engine output of the Priority Agent.

    Recommends how much effort a candidate should invest in applying for a job
    based on previous eligibility and fit analysis, without performing eligibility
    or fit analysis itself or generating application materials.
    """

    model_config = ConfigDict(extra="ignore")

    priority_tier: PriorityTier = Field(
        ..., description="Recommended application priority tier: P0, P1, P2, P3, or SKIP"
    )
    reasoning: str = Field(
        ..., description="Evidence-based reasoning explaining the recommended priority tier"
    )
    decision_factors: List[str] = Field(
        default_factory=list,
        description="Primary reasons supporting the priority recommendation (e.g., 'Eligible', 'Strong technical alignment')",
    )
    tradeoffs: List[str] = Field(
        default_factory=list,
        description="Observations that reduced priority without acting as hard blockers (e.g., 'Limited cloud experience')",
    )
    confidence_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Confidence level in the recommendation between 0.0 and 1.0 reflecting certainty",
    )


class AgentExecutionMeta(BaseModel):
    """Telemetry and execution metadata for AI agent reasoning runs."""

    model_config = ConfigDict(extra="ignore")

    agent_version: str = Field(
        default="1.0.0", description="Version of agent reasoning pipeline"
    )
    execution_time_ms: float = Field(
        ..., ge=0.0, description="Total execution latency in milliseconds"
    )
    llm_model_used: str = Field(
        default="gemini-2.5-flash", description="Primary LLM engine utilized"
    )
    total_tokens_used: Optional[int] = Field(
        default=None, ge=0, description="Total token consumption"
    )
    cached_response: bool = Field(
        default=False, description="Flag indicating if result was returned from Redis cache"
    )


class EvaluationReport(BaseModel):
    """
    Unified Multi-Agent Evaluation Report domain model.
    
    Answers the singular core question: Should this candidate spend time applying to this job?
    Contains baseline eligibility, qualitative fit, priority decision, supporting evidence, and telemetry.
    Generative application content (tailored bullet suggestions, cover letter talking points, resume rewrites)
    has been decoupled into the downstream Resume Tailoring domain.
    """

    model_config = ConfigDict(extra="ignore")

    evaluation_id: str = Field(
        ..., description="Unique evaluation report UUID"
    )
    candidate_id: str = Field(
        ..., description="ID of the evaluated candidate"
    )
    job_id: str = Field(
        ..., description="ID of the evaluated job posting"
    )
    evaluated_at: datetime = Field(
        default_factory=datetime.utcnow, description="Timestamp when evaluation was executed"
    )
    overall_decision: str = Field(
        ..., description="Definitive decision on whether candidate should apply (e.g., 'APPLY', 'PASS', 'CONSIDER')"
    )
    confidence_score: Optional[float] = Field(
        default=None, ge=0.0, le=1.0, description="Overall confidence level in the evaluation decision (0.0 to 1.0)"
    )
    eligibility: EligibilityResult = Field(
        ..., description="Baseline eligibility evaluation results"
    )
    fit: FitResult = Field(
        ..., description="Qualitative fit alignment evaluation results"
    )
    priority: Optional[PriorityResult] = Field(
        default=None, description="Strategic priority recommendation"
    )
    supporting_evidence: List[str] = Field(
        default_factory=list,
        description="Generic supporting evidence consolidated across evaluation checks (SQL, MCP, databases, or vector retrieval)",
    )
    execution_metadata: Optional[AgentExecutionMeta] = Field(
        default=None, description="Telemetry and execution metrics"
    )

    @field_validator("evaluated_at")
    @classmethod
    def validate_evaluated_at(cls, v: datetime) -> datetime:
        """Ensure evaluated_at is not in the future."""
        if v > datetime.utcnow():
            raise ValueError("evaluation timestamp cannot be in the future")
        return v
