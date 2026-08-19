# Opportunity IQ (personal multi-agent job application assistant)

**Opportunity IQ** is an intelligent, multi-agent assistant designed to automate and optimize the personal job application lifecycle. It ingested job postings from major Applicant Tracking Systems (ATS) like Greenhouse, Lever, and LinkedIn, evaluates candidate qualifications using RAG over candidate resumes and profiles, and coordinates specialized LLM reasoning agents to determine eligibility, fit, and priority.

---

## 🏗️ Project Architecture

```text
opportunity-iq/
│
├── app/                        # Main FastAPI application logic
│   ├── agents/                 # LLM Multi-agent reasoning suite
│   │   ├── eligibility.py      # Hard requirement & baseline eligibility agent
│   │   ├── fit.py              # Qualitative alignment & depth evaluation agent
│   │   ├── priority.py         # Strategic ranking & prioritization agent
│   │   └── prompts/            # System prompt templates & guardrails
│   │
│   ├── ingestion/              # ATS & Board Ingestion Adapters
│   │   ├── greenhouse.py       # Greenhouse job board scraper/API client
│   │   ├── lever.py            # Lever job posting adapter
│   │   └── linkedin.py         # LinkedIn job description extractor
│   │
│   ├── rag/                    # Retrieval-Augmented Generation engine
│   │   ├── chunking.py         # Resume & profile semantic chunker
│   │   ├── embeddings.py       # Vector embedding generation pipeline
│   │   └── retrieval.py        # Qdrant hybrid vector search & reranking
│   │
│   ├── models/                 # Pydantic schemas & ORM entities
│   │   ├── candidate.py        # Candidate profile & resume data models
│   │   ├── job.py              # Job posting & extracted requirements schema
│   │   ├── evaluation.py       # Multi-agent score cards & feedback models
│   │   └── __init__.py
│   │
│   ├── storage/                # Data persistence layer
│   │   ├── db.py               # Async SQLAlchemy database session engine
│   │   ├── repositories.py     # CRUD repository access patterns
│   │   └── cache.py            # Redis caching client & decorator helpers
│   │
│   ├── services/               # Core business orchestration services
│   ├── utils/                  # Shared helper functions & loggers
│   ├── config.py               # Pydantic Settings application config
│   ├── main.py                 # FastAPI application entrypoint
│   └── __init__.py
│
├── data/                       # Local storage (Gitignored private data)
│   ├── resumes/                # Uploaded PDF/Markdown candidate resumes
│   ├── candidate_profiles/     # Structured candidate background profiles
│   ├── jobs/                   # Saved job raw payloads & snapshots
│   └── outputs/                # Generated tailored resumes & evaluation cards
│
├── tests/                      # Unit and integration test suite (mirrors app/)
├── requirements.txt            # Python dependency specifications
├── .env.example                # Template environment variable configuration
├── .gitignore                  # Git exclusion rules (safeguards candidate data)
├── docker-compose.yml          # Container setup (Postgres, Qdrant, Redis, App)
└── README.md                   # Project documentation
```

---

## ⚡ Core Component Roadmap

1. **Ingestion Layer (`app/ingestion/`)**: Scrapes and parses structured job postings from Greenhouse, Lever, and LinkedIn.
2. **RAG Pipeline (`app/rag/`)**: Chunks candidate resumes and profiles into Qdrant vector database for semantic context retrieval.
3. **Multi-Agent Reasoning (`app/agents/`)**:
   - **Eligibility Agent**: Evaluates strict prerequisites (years of experience, visa, location, tech stack).
   - **Fit Agent**: Analyzes domain relevance, accomplishments, leadership, and role alignment.
   - **Priority Agent**: Computes a holistic score to rank applications by ROI and strategic fit.
4. **Persistence & Caching (`app/storage/`)**: Uses PostgreSQL for structured application state tracking and Redis for caching LLM evaluations.

---

## 🚀 Getting Started

### 1. Environment Setup

Copy `.env.example` to `.env` and set your API keys:

```bash
cp .env.example .env
```

### 2. Local Docker Infrastructure

Spin up PostgreSQL, Qdrant, and Redis:

```bash
docker compose up -d postgres qdrant redis
```

### 3. Run FastAPI Backend

Activate a virtual environment, install dependencies, and start the development server:

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Access API interactive docs at: `http://localhost:8000/docs`

---

## 🔒 Security Note
Personal candidate files stored inside `data/resumes/`, `data/candidate_profiles/`, and `data/outputs/` are strictly excluded from git tracking via `.gitignore`.
