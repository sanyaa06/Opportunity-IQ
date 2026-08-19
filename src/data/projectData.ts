import { FileNode, DockerService, EnvVariable } from '../types';

export const projectTree: FileNode = {
  name: 'opportunity-iq',
  path: 'opportunity-iq',
  type: 'folder',
  description: 'Root project directory for Opportunity IQ assistant',
  children: [
    {
      name: 'app',
      path: 'opportunity-iq/app',
      type: 'folder',
      description: 'FastAPI application package',
      children: [
        {
          name: 'agents',
          path: 'opportunity-iq/app/agents',
          type: 'folder',
          description: 'LLM Multi-agent reasoning suite',
          children: [
            {
              name: 'prompts',
              path: 'opportunity-iq/app/agents/prompts',
              type: 'folder',
              description: 'Jinja2 system prompts and evaluation guidelines',
              children: [
                {
                  name: '.gitkeep',
                  path: 'opportunity-iq/app/agents/prompts/.gitkeep',
                  type: 'file',
                  language: 'text',
                  content: '',
                },
                {
                  name: 'README.md',
                  path: 'opportunity-iq/app/agents/prompts/README.md',
                  type: 'file',
                  language: 'markdown',
                  content: `# Agent Prompt Templates Directory\n\nStore system prompts, evaluation guidelines, few-shot examples, and output schemas here for each agent:\n- \`eligibility_system_prompt.jinja2\`\n- \`fit_system_prompt.jinja2\`\n- \`priority_system_prompt.jinja2\``,
                }
              ]
            },
            {
              name: '__init__.py',
              path: 'opportunity-iq/app/agents/__init__.py',
              type: 'file',
              language: 'python',
              content: `"""\nMulti-Agent Reasoning Subpackage.\nContains specialized reasoning agents for Eligibility, Qualitative Fit, and Application Priority.\n"""`,
            },
            {
              name: 'eligibility.py',
              path: 'opportunity-iq/app/agents/eligibility.py',
              type: 'file',
              language: 'python',
              badge: 'Agent',
              content: `"""\nEligibility Agent Stub.\nEvaluates candidate hard constraints (years of experience, visa/citizenship, required skills, degree).\n"""\n\nfrom typing import Dict, Any\n\n\nclass EligibilityAgent:\n    """Agent responsible for checking strict requirement eligibility against job specs."""\n\n    def __init__(self, model_name: str = "gemini-2.5-flash"):\n        self.model_name = model_name\n\n    async def evaluate_eligibility(\n        self, candidate_data: Dict[str, Any], job_data: Dict[str, Any]\n    ) -> Dict[str, Any]:\n        """\n        Stub method for evaluating hard constraint eligibility.\n        Will later invoke LLM with structured prompts and retrieve verified candidate criteria.\n        """\n        return {\n            "is_eligible": True,\n            "pass_rate": 1.0,\n            "failed_constraints": [],\n            "reasoning_summary": "Stub evaluation - Eligibility agent scaffold ready.",\n        }`,
            },
            {
              name: 'fit.py',
              path: 'opportunity-iq/app/agents/fit.py',
              type: 'file',
              language: 'python',
              badge: 'Agent',
              content: `"""\nFit Agent Stub.\nAnalyzes qualitative experience depth, domain alignment, leadership indicators, and skill match.\n"""\n\nfrom typing import Dict, Any\n\n\nclass FitAgent:\n    """Agent responsible for qualitative fit alignment analysis."""\n\n    def __init__(self, model_name: str = "gemini-2.5-flash"):\n        self.model_name = model_name\n\n    async def evaluate_fit(\n        self, candidate_context: str, job_description: str\n    ) -> Dict[str, Any]:\n        """\n        Stub method for evaluating qualitative job fit.\n        Will leverage RAG snippets from candidate resume chunks and compare against job responsibilities.\n        """\n        return {\n            "fit_score": 85,\n            "strengths": ["Domain experience alignment", "Tech stack match"],\n            "gaps": ["Unclear project scale indicator"],\n            "recommendations": ["Highlight system design experience in cover note"],\n            "reasoning_summary": "Stub evaluation - Fit agent scaffold ready.",\n        }`,
            },
            {
              name: 'priority.py',
              path: 'opportunity-iq/app/agents/priority.py',
              type: 'file',
              language: 'python',
              badge: 'Agent',
              content: `"""\nPriority Agent Stub.\nRanks job opportunities based on overall ROI, fit score, urgency, compensation alignment, and strategic preference.\n"""\n\nfrom typing import Dict, Any, List\n\n\nclass PriorityAgent:\n    """Agent responsible for computing holistic opportunity priority and action tier."""\n\n    def __init__(self, model_name: str = "gemini-2.5-flash"):\n        self.model_name = model_name\n\n    async def calculate_priority(\n        self, eligibility_result: Dict[str, Any], fit_result: Dict[str, Any], job_meta: Dict[str, Any]\n    ) -> Dict[str, Any]:\n        """\n        Stub method for priority ranking computation.\n        Combines deterministic rules and LLM strategic reasoning to assign Priority Tier (P0, P1, P2, Skip).\n        """\n        return {\n            "priority_tier": "P1",\n            "composite_score": 88.5,\n            "action_recommendation": "Apply immediately with customized resume",\n            "reasoning_summary": "Stub priority ranking - Priority agent scaffold ready.",\n        }`,
            }
          ]
        },
        {
          name: 'ingestion',
          path: 'opportunity-iq/app/ingestion',
          type: 'folder',
          description: 'ATS & Board Ingestion Adapters',
          children: [
            {
              name: '__init__.py',
              path: 'opportunity-iq/app/ingestion/__init__.py',
              type: 'file',
              language: 'python',
              content: `"""\nJob Ingestion Package.\nContains platform-specific ingestion adapters for Greenhouse, Lever, and LinkedIn.\n"""`,
            },
            {
              name: 'greenhouse.py',
              path: 'opportunity-iq/app/ingestion/greenhouse.py',
              type: 'file',
              language: 'python',
              badge: 'Adapter',
              content: `"""\nGreenhouse Ingestion Adapter Stub.\nFetches and standardizes job postings from Greenhouse API / public job boards.\n"""\n\nfrom typing import Dict, Any, Optional\n\n\nclass GreenhouseAdapter:\n    """Ingestion adapter for Greenhouse job postings."""\n\n    def __init__(self, board_token: Optional[str] = None):\n        self.board_token = board_token\n\n    async def fetch_job(self, job_id: str) -> Dict[str, Any]:\n        """Stub method to fetch a job posting from Greenhouse."""\n        return {\n            "source": "greenhouse",\n            "job_id": job_id,\n            "title": "Software Engineer (Greenhouse Stub)",\n            "company": "Example Corp",\n            "location": "Remote",\n            "description": "Raw description content placeholder.",\n            "requirements": [],\n        }`,
            },
            {
              name: 'lever.py',
              path: 'opportunity-iq/app/ingestion/lever.py',
              type: 'file',
              language: 'python',
              badge: 'Adapter',
              content: `"""\nLever Ingestion Adapter Stub.\nFetches and parses job postings hosted on Lever postings pages.\n"""\n\nfrom typing import Dict, Any, Optional\n\n\nclass LeverAdapter:\n    """Ingestion adapter for Lever job postings."""\n\n    def __init__(self, api_key: Optional[str] = None):\n        self.api_key = api_key\n\n    async def fetch_job(self, posting_id: str) -> Dict[str, Any]:\n        """Stub method to fetch a job posting from Lever."""\n        return {\n            "source": "lever",\n            "job_id": posting_id,\n            "title": "Senior AI Engineer (Lever Stub)",\n            "company": "TechScale Inc",\n            "location": "San Francisco, CA / Remote",\n            "description": "Raw Lever job description placeholder.",\n            "requirements": [],\n        }`,
            },
            {
              name: 'linkedin.py',
              path: 'opportunity-iq/app/ingestion/linkedin.py',
              type: 'file',
              language: 'python',
              badge: 'Adapter',
              content: `"""\nLinkedIn Ingestion Adapter Stub.\nParses job details from LinkedIn URL inputs or exported job description text.\n"""\n\nfrom typing import Dict, Any, Optional\n\n\nclass LinkedInAdapter:\n    """Ingestion adapter for LinkedIn job listings."""\n\n    def __init__(self, session_cookie: Optional[str] = None):\n        self.session_cookie = session_cookie\n\n    async def fetch_job(self, linkedin_url: str) -> Dict[str, Any]:\n        """Stub method to extract job content from LinkedIn job posting URL."""\n        return {\n            "source": "linkedin",\n            "url": linkedin_url,\n            "title": "Lead Machine Learning Engineer (LinkedIn Stub)",\n            "company": "Innovation Labs",\n            "location": "Hybrid - New York, NY",\n            "description": "Raw LinkedIn text content placeholder.",\n            "requirements": [],\n        }`,
            }
          ]
        },
        {
          name: 'rag',
          path: 'opportunity-iq/app/rag',
          type: 'folder',
          description: 'Retrieval-Augmented Generation engine',
          children: [
            {
              name: '__init__.py',
              path: 'opportunity-iq/app/rag/__init__.py',
              type: 'file',
              language: 'python',
              content: `"""\nRetrieval-Augmented Generation (RAG) Subpackage.\nHandles candidate profile chunking, embedding generation, and Qdrant vector retrieval.\n"""`,
            },
            {
              name: 'chunking.py',
              path: 'opportunity-iq/app/rag/chunking.py',
              type: 'file',
              language: 'python',
              badge: 'RAG',
              content: `"""\nResume and Document Chunking Module Stub.\nSplits resumes, work histories, and candidate project portfolios into semantic chunks.\n"""\n\nfrom typing import List, Dict, Any\n\n\nclass DocumentChunker:\n    """Semantic chunking helper for markdown/PDF candidate profiles and resumes."""\n\n    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 50):\n        self.chunk_size = chunk_size\n        self.chunk_overlap = chunk_overlap\n\n    def chunk_text(self, text: str, metadata: Dict[str, Any] = None) -> List[Dict[str, Any]]:\n        return [\n            {\n                "chunk_id": "chunk_0",\n                "content": text[: self.chunk_size],\n                "metadata": metadata or {},\n            }\n        ]`,
            },
            {
              name: 'embeddings.py',
              path: 'opportunity-iq/app/rag/embeddings.py',
              type: 'file',
              language: 'python',
              badge: 'RAG',
              content: `"""\nEmbeddings Pipeline Stub.\nGenerates vector representations for candidate chunks and job requirement criteria.\n"""\n\nfrom typing import List\n\n\nclass EmbeddingsPipeline:\n    """Pipeline for vector embedding generation using Gemini or OpenAI embedding models."""\n\n    def __init__(self, model_name: str = "text-embedding-004"):\n        self.model_name = model_name\n\n    async def generate_embeddings(self, texts: List[str]) -> List[List[float]]:\n        return [[0.0] * 768 for _ in texts]`,
            },
            {
              name: 'retrieval.py',
              path: 'opportunity-iq/app/rag/retrieval.py',
              type: 'file',
              language: 'python',
              badge: 'RAG',
              content: `"""\nQdrant Vector Retrieval Engine Stub.\nQueries vector index for relevant candidate experience chunks matching job posting requirements.\n"""\n\nfrom typing import List, Dict, Any\n\n\nclass RetrievalEngine:\n    """Retrieval service interacting with Qdrant vector database."""\n\n    def __init__(self, collection_name: str = "candidate_chunks"):\n        self.collection_name = collection_name\n\n    async def retrieve_relevant_chunks(\n        self, query: str, top_k: int = 5\n    ) -> List[Dict[str, Any]]:\n        return [\n            {\n                "chunk_id": "chunk_stub_1",\n                "score": 0.92,\n                "content": "Led development of distributed Python microservices and vector search engine.",\n                "metadata": {"section": "Work Experience", "company": "Prior Corp"},\n            }\n        ]`,
            }
          ]
        },
        {
          name: 'models',
          path: 'opportunity-iq/app/models',
          type: 'folder',
          description: 'Pydantic schemas and domain models',
          children: [
            {
              name: '__init__.py',
              path: 'opportunity-iq/app/models/__init__.py',
              type: 'file',
              language: 'python',
              content: `"""\nData Models Subpackage.\nDefines Pydantic schemas and database entities for candidates, jobs, and evaluations.\n"""\n\nfrom app.models.candidate import CandidateProfile, Resume\nfrom app.models.job import JobPosting\nfrom app.models.evaluation import EvaluationReport\n\n__all__ = ["CandidateProfile", "Resume", "JobPosting", "EvaluationReport"]`,
            },
            {
              name: 'candidate.py',
              path: 'opportunity-iq/app/models/candidate.py',
              type: 'file',
              language: 'python',
              badge: 'Schema',
              content: `from typing import List, Optional, Dict, Any\nfrom pydantic import BaseModel, Field\n\nclass Resume(BaseModel):\n    id: Optional[str] = None\n    filename: str\n    file_path: str\n    parsed_markdown: Optional[str] = None\n    created_at: Optional[str] = None\n\nclass CandidateProfile(BaseModel):\n    id: Optional[str] = None\n    full_name: str\n    email: str\n    years_of_experience: float\n    target_roles: List[str] = Field(default_factory=list)\n    skills: List[str] = Field(default_factory=list)\n    resumes: List[Resume] = Field(default_factory=list)\n    metadata: Dict[str, Any] = Field(default_factory=dict)`,
            },
            {
              name: 'job.py',
              path: 'opportunity-iq/app/models/job.py',
              type: 'file',
              language: 'python',
              badge: 'Schema',
              content: `from typing import List, Optional, Dict, Any\nfrom pydantic import BaseModel, Field\n\nclass JobPosting(BaseModel):\n    id: Optional[str] = None\n    title: str\n    company: str\n    source_platform: str  # greenhouse, lever, linkedin\n    source_url: Optional[str] = None\n    location: Optional[str] = "Remote"\n    raw_description: str\n    required_skills: List[str] = Field(default_factory=list)\n    min_years_experience: Optional[float] = None\n    salary_range: Optional[str] = None\n    status: str = "ingested"\n    metadata: Dict[str, Any] = Field(default_factory=dict)`,
            },
            {
              name: 'evaluation.py',
              path: 'opportunity-iq/app/models/evaluation.py',
              type: 'file',
              language: 'python',
              badge: 'Schema',
              content: `from typing import List, Optional, Dict, Any\nfrom pydantic import BaseModel, Field\n\nclass EvaluationReport(BaseModel):\n    job_id: str\n    candidate_id: str\n    is_eligible: bool\n    eligibility_score: float\n    fit_score: float\n    priority_tier: str  # P0, P1, P2, Skip\n    composite_score: float\n    strengths: List[str] = Field(default_factory=list)\n    gaps: List[str] = Field(default_factory=list)\n    action_items: List[str] = Field(default_factory=list)\n    agent_reasoning_logs: Dict[str, Any] = Field(default_factory=dict)`,
            }
          ]
        },
        {
          name: 'storage',
          path: 'opportunity-iq/app/storage',
          type: 'folder',
          description: 'Database ORM & Redis Cache layer',
          children: [
            {
              name: '__init__.py',
              path: 'opportunity-iq/app/storage/__init__.py',
              type: 'file',
              language: 'python',
              content: `"""Storage Subpackage."""`,
            },
            {
              name: 'db.py',
              path: 'opportunity-iq/app/storage/db.py',
              type: 'file',
              language: 'python',
              badge: 'SQLAlchemy',
              content: `"""PostgreSQL Database Engine & Session Management Stub."""\n\nfrom sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker\nfrom sqlalchemy.orm import declarative_base\nfrom app.config import settings\n\nengine = create_async_engine(settings.DATABASE_URL, echo=settings.DEBUG, future=True)\nAsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)\nBase = declarative_base()`,
            },
            {
              name: 'repositories.py',
              path: 'opportunity-iq/app/storage/repositories.py',
              type: 'file',
              language: 'python',
              badge: 'CRUD',
              content: `"""Database Repositories Stub."""\n\nfrom typing import List, Optional, Dict, Any\n\nclass JobRepository:\n    async def create_job(self, job_data: Dict[str, Any]) -> Dict[str, Any]:\n        return {"id": "job_123_stub", **job_data}\n\nclass ApplicationRepository:\n    async def log_evaluation(self, evaluation_data: Dict[str, Any]) -> Dict[str, Any]:\n        return {"evaluation_id": "eval_456_stub", **evaluation_data}`,
            },
            {
              name: 'cache.py',
              path: 'opportunity-iq/app/storage/cache.py',
              type: 'file',
              language: 'python',
              badge: 'Redis',
              content: `"""Redis Caching Client Stub."""\n\nfrom typing import Optional, Any\n\nclass CacheManager:\n    def __init__(self, host: str = "localhost", port: int = 6379):\n        self.host = host\n        self.port = port\n\n    async def get(self, key: str) -> Optional[Any]:\n        return None\n\n    async def set(self, key: str, value: Any, ttl_seconds: int = 3600) -> bool:\n        return True`,
            }
          ]
        },
        {
          name: 'services',
          path: 'opportunity-iq/app/services',
          type: 'folder',
          description: 'Business orchestration service layer',
          children: [
            {
              name: '__init__.py',
              path: 'opportunity-iq/app/services/__init__.py',
              type: 'file',
              language: 'python',
              content: `"""Services Subpackage."""`,
            },
            {
              name: '.gitkeep',
              path: 'opportunity-iq/app/services/.gitkeep',
              type: 'file',
              language: 'text',
              content: '',
            }
          ]
        },
        {
          name: 'utils',
          path: 'opportunity-iq/app/utils',
          type: 'folder',
          description: 'Shared utility modules and loggers',
          children: [
            {
              name: '__init__.py',
              path: 'opportunity-iq/app/utils/__init__.py',
              type: 'file',
              language: 'python',
              content: `"""Utils Subpackage."""`,
            },
            {
              name: '.gitkeep',
              path: 'opportunity-iq/app/utils/.gitkeep',
              type: 'file',
              language: 'text',
              content: '',
            }
          ]
        },
        {
          name: '__init__.py',
          path: 'opportunity-iq/app/__init__.py',
          type: 'file',
          language: 'python',
          content: `"""Opportunity IQ Application Package."""\n__version__ = "0.1.0"`,
        },
        {
          name: 'config.py',
          path: 'opportunity-iq/app/config.py',
          type: 'file',
          language: 'python',
          badge: 'Settings',
          content: `from pydantic_settings import BaseSettings\n\nclass Settings(BaseSettings):\n    APP_NAME: str = "Opportunity IQ"\n    APP_ENV: str = "development"\n    DATABASE_URL: str = "postgresql+asyncpg://opportunity_user:password@localhost:5432/opportunity_iq_db"\n    QDRANT_HOST: str = "localhost"\n    QDRANT_PORT: int = 6333\n    REDIS_HOST: str = "localhost"\n    REDIS_PORT: int = 6379\n    GEMINI_API_KEY: str = ""\n\nsettings = Settings()`,
        },
        {
          name: 'main.py',
          path: 'opportunity-iq/app/main.py',
          type: 'file',
          language: 'python',
          badge: 'FastAPI',
          content: `from fastapi import FastAPI\nfrom app.config import settings\n\napp = FastAPI(title=settings.APP_NAME)\n\n@app.get("/health")\nasync def health_check():\n    return {"status": "online", "app_name": settings.APP_NAME}`,
        }
      ]
    },
    {
      name: 'data',
      path: 'opportunity-iq/data',
      type: 'folder',
      description: 'Local storage (Gitignored private candidate data)',
      children: [
        {
          name: 'resumes',
          path: 'opportunity-iq/data/resumes',
          type: 'folder',
          badge: 'Gitignored',
          description: 'Candidate PDF / Markdown resumes',
          children: [
            {
              name: '.gitkeep',
              path: 'opportunity-iq/data/resumes/.gitkeep',
              type: 'file',
              language: 'text',
              content: '# Gitkeep for resumes folder (gitignored personal data)',
            }
          ]
        },
        {
          name: 'candidate_profiles',
          path: 'opportunity-iq/data/candidate_profiles',
          type: 'folder',
          badge: 'Gitignored',
          description: 'Candidate work history & skill portfolios',
          children: [
            {
              name: '.gitkeep',
              path: 'opportunity-iq/data/candidate_profiles/.gitkeep',
              type: 'file',
              language: 'text',
              content: '# Gitkeep for candidate profiles folder',
            }
          ]
        },
        {
          name: 'jobs',
          path: 'opportunity-iq/data/jobs',
          type: 'folder',
          description: 'Saved raw job payloads',
          children: [
            {
              name: '.gitkeep',
              path: 'opportunity-iq/data/jobs/.gitkeep',
              type: 'file',
              language: 'text',
              content: '# Gitkeep for jobs folder',
            }
          ]
        },
        {
          name: 'outputs',
          path: 'opportunity-iq/data/outputs',
          type: 'folder',
          badge: 'Gitignored',
          description: 'Generated evaluation scorecards & tailored notes',
          children: [
            {
              name: '.gitkeep',
              path: 'opportunity-iq/data/outputs/.gitkeep',
              type: 'file',
              language: 'text',
              content: '# Gitkeep for outputs folder',
            }
          ]
        }
      ]
    },
    {
      name: 'tests',
      path: 'opportunity-iq/tests',
      type: 'folder',
      description: 'Test suite (mirrors app/ folder structure)',
      children: [
        {
          name: 'agents',
          path: 'opportunity-iq/tests/agents',
          type: 'folder',
          children: [
            {
              name: '__init__.py',
              path: 'opportunity-iq/tests/agents/__init__.py',
              type: 'file',
              language: 'python',
              content: '',
            },
            {
              name: 'test_eligibility.py',
              path: 'opportunity-iq/tests/agents/test_eligibility.py',
              type: 'file',
              language: 'python',
              content: `import pytest\nfrom app.agents.eligibility import EligibilityAgent\n\n@pytest.mark.asyncio\nasync def test_eligibility():\n    agent = EligibilityAgent()\n    res = await agent.evaluate_eligibility({}, {})\n    assert res["is_eligible"] is True`,
            },
            {
              name: 'test_fit.py',
              path: 'opportunity-iq/tests/agents/test_fit.py',
              type: 'file',
              language: 'python',
              content: `import pytest\nfrom app.agents.fit import FitAgent\n\n@pytest.mark.asyncio\nasync def test_fit():\n    agent = FitAgent()\n    res = await agent.evaluate_fit("exp", "jd")\n    assert res["fit_score"] > 0`,
            },
            {
              name: 'test_priority.py',
              path: 'opportunity-iq/tests/agents/test_priority.py',
              type: 'file',
              language: 'python',
              content: `import pytest\nfrom app.agents.priority import PriorityAgent\n\n@pytest.mark.asyncio\nasync def test_priority():\n    agent = PriorityAgent()\n    res = await agent.calculate_priority({}, {}, {})\n    assert "priority_tier" in res`,
            }
          ]
        },
        {
          name: 'ingestion',
          path: 'opportunity-iq/tests/ingestion',
          type: 'folder',
          children: [
            {
              name: 'test_adapters.py',
              path: 'opportunity-iq/tests/ingestion/test_adapters.py',
              type: 'file',
              language: 'python',
              content: `import pytest\nfrom app.ingestion.greenhouse import GreenhouseAdapter\n\n@pytest.mark.asyncio\nasync def test_adapters():\n    adapter = GreenhouseAdapter()\n    res = await adapter.fetch_job("123")\n    assert res["source"] == "greenhouse"`,
            }
          ]
        },
        {
          name: 'rag',
          path: 'opportunity-iq/tests/rag',
          type: 'folder',
          children: [
            {
              name: 'test_rag.py',
              path: 'opportunity-iq/tests/rag/test_rag.py',
              type: 'file',
              language: 'python',
              content: `import pytest\nfrom app.rag.chunking import DocumentChunker\n\ndef test_chunking():\n    c = DocumentChunker()\n    chunks = c.chunk_text("test")\n    assert len(chunks) == 1`,
            }
          ]
        },
        {
          name: 'test_main.py',
          path: 'opportunity-iq/tests/test_main.py',
          type: 'file',
          language: 'python',
          content: `from fastapi.testclient import TestClient\nfrom app.main import app\n\nclient = TestClient(app)\n\ndef test_health():\n    res = client.get("/health")\n    assert res.status_code == 200`,
        }
      ]
    },
    {
      name: 'requirements.txt',
      path: 'opportunity-iq/requirements.txt',
      type: 'file',
      language: 'text',
      badge: 'Dependencies',
      content: `# Core API & Web Framework\nfastapi>=0.110.0,<0.112.0\nuvicorn[standard]>=0.28.0,<0.30.0\npydantic>=2.6.0,<2.8.0\npydantic-settings>=2.2.0,<2.4.0\n\n# Database & ORM\nsqlalchemy>=2.0.28,<2.1.0\nalembic>=1.13.1,<1.14.0\nasyncpg>=0.29.0,<0.30.0\npsycopg2-binary>=2.9.9,<2.10.0\n\n# Vector Database & Cache\nqdrant-client>=1.8.0,<1.10.0\nredis>=5.0.3,<5.2.0\n\n# LLM & AI Frameworks\ngoogle-genai>=0.1.0\nopenai>=1.14.0,<1.20.0\nlangchain-core>=0.1.30\n\n# Ingestion & Utils\nhttpx>=0.27.0,<0.28.0\nbeautifulsoup4>=4.12.3,<4.13.0\npython-dotenv>=1.0.1\n\n# Testing\npytest>=8.1.1\npytest-asyncio>=0.23.5`,
    },
    {
      name: '.env.example',
      path: 'opportunity-iq/.env.example',
      type: 'file',
      language: 'shell',
      badge: 'Config',
      content: `APP_NAME="Opportunity IQ"\nAPP_ENV="development"\nDATABASE_URL="postgresql+asyncpg://opportunity_user:opportunity_password_secure@localhost:5432/opportunity_iq_db"\nQDRANT_HOST="localhost"\nQDRANT_PORT=6333\nREDIS_HOST="localhost"\nREDIS_PORT=6379\nGEMINI_API_KEY="your-gemini-api-key-here"`,
    },
    {
      name: '.gitignore',
      path: 'opportunity-iq/.gitignore',
      type: 'file',
      language: 'text',
      badge: 'Security',
      content: `__pycache__/\n*.pyc\n.env\n.venv/\n.pytest_cache/\n\n# Private Personal Data Folders (MUST NOT BE COMMITTED)\ndata/resumes/*\n!data/resumes/.gitkeep\n\ndata/candidate_profiles/*\n!data/candidate_profiles/.gitkeep\n\ndata/outputs/*\n!data/outputs/.gitkeep`,
    },
    {
      name: 'docker-compose.yml',
      path: 'opportunity-iq/docker-compose.yml',
      type: 'file',
      language: 'yaml',
      badge: 'Docker',
      content: `version: '3.8'\nservices:\n  app:\n    build: .\n    ports: ["8000:8000"]\n  postgres:\n    image: postgres:16-alpine\n    ports: ["5432:5432"]\n  qdrant:\n    image: qdrant/qdrant:v1.8.2\n    ports: ["6333:6333"]\n  redis:\n    image: redis:7-alpine\n    ports: ["6379:6379"]`,
    },
    {
      name: 'README.md',
      path: 'opportunity-iq/README.md',
      type: 'file',
      language: 'markdown',
      badge: 'Docs',
      content: `# Opportunity IQ\nPersonal multi-agent job application assistant.\n\n## Quick Start\n\`\`\`bash\ncp .env.example .env\ndocker compose up -d\npython -m venv .venv && source .venv/bin/activate\npip install -r requirements.txt\nuvicorn app.main:app --reload\n\`\`\``,
    }
  ]
};

export const dockerServices: DockerService[] = [
  {
    name: 'FastAPI Backend',
    containerName: 'opportunity_iq_app',
    image: 'python:3.11-slim',
    ports: ['8000:8000'],
    purpose: 'Core API server hosting multi-agent reasoning, ingestion handlers & RAG pipelines.',
    volumes: ['./app:/app/app', './data:/app/data'],
    status: 'configured',
  },
  {
    name: 'PostgreSQL DB',
    containerName: 'opportunity_iq_postgres',
    image: 'postgres:16-alpine',
    ports: ['5432:5432'],
    purpose: 'Relational storage for job postings, application logs, and multi-agent evaluation scorecards.',
    volumes: ['postgres_data:/var/lib/postgresql/data'],
    status: 'configured',
  },
  {
    name: 'Qdrant Vector DB',
    containerName: 'opportunity_iq_qdrant',
    image: 'qdrant/qdrant:v1.8.2',
    ports: ['6333:6333', '6334:6334'],
    purpose: 'Vector search database holding semantic chunks of candidate experience and resume criteria.',
    volumes: ['qdrant_storage:/qdrant/storage'],
    status: 'configured',
  },
  {
    name: 'Redis Cache',
    containerName: 'opportunity_iq_redis',
    image: 'redis:7-alpine',
    ports: ['6379:6379'],
    purpose: 'High-speed in-memory cache for LLM reasoning sessions, ATS query caching, and rate limit tracking.',
    volumes: ['redis_data:/data'],
    status: 'configured',
  },
];

export const envVariables: EnvVariable[] = [
  { key: 'APP_NAME', defaultValue: 'Opportunity IQ', description: 'Application display name', category: 'App' },
  { key: 'APP_ENV', defaultValue: 'development', description: 'Runtime environment stage', category: 'App' },
  { key: 'DATABASE_URL', defaultValue: 'postgresql+asyncpg://opportunity_user:sec...@localhost:5432/opportunity_iq_db', description: 'Postgres async connection string', category: 'PostgreSQL' },
  { key: 'QDRANT_HOST', defaultValue: 'localhost', description: 'Qdrant vector engine host address', category: 'Qdrant' },
  { key: 'QDRANT_PORT', defaultValue: '6333', description: 'Qdrant REST API port', category: 'Qdrant' },
  { key: 'REDIS_HOST', defaultValue: 'localhost', description: 'Redis cache host address', category: 'Redis' },
  { key: 'REDIS_PORT', defaultValue: '6379', description: 'Redis client port', category: 'Redis' },
  { key: 'GEMINI_API_KEY', defaultValue: 'your-gemini-api-key-here', description: 'Gemini 2.5 Flash API Key for Agent reasoning', category: 'LLM' },
  { key: 'OPENAI_API_KEY', defaultValue: 'your-openai-api-key-here', description: 'Alternative OpenAI API Key', category: 'LLM' },
  { key: 'GREENHOUSE_BOARD_TOKEN', defaultValue: 'optional', description: 'Greenhouse API token for board access', category: 'ATS' },
  { key: 'LEVER_API_KEY', defaultValue: 'optional', description: 'Lever postings API key', category: 'ATS' },
];
