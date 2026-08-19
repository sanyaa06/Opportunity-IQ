# Agent Development Guidelines

This document defines the implementation standards for OpportunityIQ. All code changes must follow these guidelines unless explicitly overridden by the task prompt.

---

# Project Architecture

OpportunityIQ follows Clean Architecture.

Maintain strict separation of concerns.

## Infrastructure

Responsible for external integrations only.

Examples:

- LLM providers
- Browser automation
- Database
- External APIs
- Qdrant
- Redis

Infrastructure modules must never contain business logic.

---

## Services

Services orchestrate workflows.

Responsibilities include:

- coordinating components
- sequencing operations
- delegating work
- propagating exceptions

Services must not contain SQL, browser automation, or prompt engineering.

---

## Repositories

Repositories own all database interactions.

Repositories should:

- perform ORM operations
- translate ORM models
- handle transactions
- raise repository-specific exceptions

Repositories must not perform business reasoning.

---

## Agents

Agents own evaluation logic.

Agents may:

- invoke LLM providers
- perform deterministic reasoning
- construct domain models

Agents must not access databases directly.

---

## Providers

Providers are infrastructure adapters.

They may:

- initialize SDKs
- invoke APIs
- parse responses

They must not contain:

- prompt engineering
- orchestration
- business logic
- schema validation

---

# Domain Models

Domain models are the source of truth.

Use existing Pydantic models.

Do not modify models unless the task explicitly requires it.

Serialize models using:

```python
model_dump(mode="json")
```

Validate using:

```python
Model.model_validate(...)
```

Never manually construct dictionaries that duplicate domain models.

---

# Error Handling

Always use exception chaining.

Example:

```python
raise RepositoryError(...) from exc
```

Never swallow exceptions.

Never silently ignore failures.

Reuse the existing exception hierarchy whenever possible.

---

# Logging

Use a module-level logger.

Log only lifecycle events.

Examples:

- started
- completed
- persisted
- fetched
- updated
- skipped
- archived

Never log:

- API keys
- prompts
- candidate information
- resumes
- job descriptions
- provider credentials
- raw SQL
- raw LLM responses

---

# Typing

All public functions must be fully typed.

Prefer:

```python
list[JobPosting]
dict[str, Any]
```

Avoid untyped APIs.

---

# Documentation

Public classes and methods should include concise docstrings.

Do not over-document trivial code.

Prefer readable code over excessive comments.

---

# Repository Pattern

All persistence must flow through repositories.

Never place SQLAlchemy logic inside:

- agents
- services
- FastAPI endpoints

Repositories own:

- CRUD
- transactions
- updates
- queries

---

# FastAPI

Endpoints should:

- validate inputs
- delegate to services
- convert exceptions to HTTP responses

Endpoints must not contain business logic.

---

# LLM Usage

Only agents invoke LLM providers.

Services must remain provider-agnostic.

Providers must remain model-agnostic except for configuration.

Never embed prompts inside services.

---

# Testing

Every implementation should include appropriate tests.

Prefer unit tests.

Mock external dependencies.

Avoid network access.

Update existing tests when behavior changes.

Run the relevant pytest suite after implementation.

Existing tests must continue to pass.

---

# Performance

Reuse existing services.

Avoid duplicate logic.

Avoid unnecessary database queries.

Prefer deterministic implementations over repeated LLM calls.

---

# Code Changes

Modify only the files necessary for the requested task.

Do not refactor unrelated code.

Do not introduce new abstractions unless they clearly improve the existing architecture.

Preserve backward compatibility whenever possible.

---

# Project Principles

Favor:

- simplicity
- readability
- determinism
- composability
- testability

Avoid:

- hidden side effects
- duplicated logic
- unnecessary abstractions
- tight coupling

---

# Modules That Must Not Be Modified

Unless explicitly requested, do not modify:

- Resume extraction pipeline
- Prompt files
- LLM provider implementations
- BrowserManager
- Job normalizer
- Job deduplicator
- Existing domain models
- Existing exception hierarchy

---

# Deliverables

For each task:

1. Implement only the requested functionality.
2. Follow the existing project architecture.
3. Reuse existing components whenever possible.
4. Add or update tests.
5. Run the relevant pytest suite.
6. Ensure existing tests continue to pass.