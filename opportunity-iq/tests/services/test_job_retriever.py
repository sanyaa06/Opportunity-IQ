"""Tests for the job retrieval service."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.models.job import JobPosting
from app.services.job_retriever import JobRetrieverService, JobRetrieverError


class FakeVectorStore:
    def __init__(self, results):
        self.results = results
        self.calls = []

    def search(
        self,
        *,
        collection_name,
        query_vector,
        query_filter,
        limit,
        score_threshold,
    ):
        self.calls.append(
            {
                "collection_name": collection_name,
                "query_vector": query_vector,
                "query_filter": query_filter,
                "limit": limit,
                "score_threshold": score_threshold,
            }
        )
        return self.results


@pytest.fixture
def sample_job_posting():
    return JobPosting(
        job_id="job-1",
        title="Data Scientist",
        company_name="AI Labs",
        location="Remote",
        raw_description="Summary: Build ML systems. Responsibilities: Ship models.",
        source_info={
            "platform": "naukri",
            "external_job_id": "job-1",
            "original_url": "https://example.com/job-1",
        },
    )


def test_job_retriever_builds_query_and_searches_qdrant(sample_job_posting):
    vector_store = FakeVectorStore(
        [
            SimpleNamespace(
                score=0.88,
                payload={"text": "Ship models.", "job_id": "persisted-uuid"},
            ),
            SimpleNamespace(
                score=0.91,
                payload={"text": "Build ML systems.", "job_id": "persisted-uuid"},
            ),
        ]
    )
    embedding_pipeline = MagicMock()
    embedding_pipeline.generate_embeddings.return_value = [[0.1, 0.2]]

    retriever = JobRetrieverService(
        embedding_pipeline=embedding_pipeline,
        vector_store=vector_store,
        collection_name="job_chunks",
        top_k=2,
        score_threshold=0.5,
    )

    retrieved = retriever.retrieve(
        job_id="persisted-uuid",
        job_posting=sample_job_posting,
    )

    assert len(retrieved) == 2
    assert retrieved[0]["score"] == 0.91
    assert retrieved[1]["score"] == 0.88
    assert retrieved[0]["payload"]["text"] == "Build ML systems."
    assert retrieved[1]["payload"]["text"] == "Ship models."
    assert vector_store.calls[0]["query_vector"] == [0.1, 0.2]
    query_filter = vector_store.calls[0]["query_filter"]
    assert query_filter.must[0].key == "job_id"
    assert query_filter.must[0].match.value == "persisted-uuid"
    assert vector_store.calls[0]["limit"] == 2
    assert vector_store.calls[0]["score_threshold"] == 0.5
    embedding_pipeline.generate_embeddings.assert_called_once()


def test_job_retriever_raises_on_qdrant_failure(sample_job_posting):
    vector_store = MagicMock()
    vector_store.search.side_effect = RuntimeError("qdrant down")
    embedding_pipeline = MagicMock()
    embedding_pipeline.generate_embeddings.return_value = [[0.1, 0.2]]

    retriever = JobRetrieverService(
        embedding_pipeline=embedding_pipeline,
        vector_store=vector_store,
        collection_name="job_chunks",
    )

    with pytest.raises(
        JobRetrieverError,
        match="Failed to retrieve job context",
    ) as exc_info:
        retriever.retrieve(job_id="job-1", job_posting=sample_job_posting)

    assert isinstance(exc_info.value.__cause__, RuntimeError)
    search_kwargs = vector_store.search.call_args.kwargs
    assert "query_vector" in search_kwargs
    assert "query_filter" in search_kwargs
    assert "vector" not in search_kwargs
    assert "filter" not in search_kwargs


def test_job_retriever_requires_configured_vector_store(sample_job_posting):
    embedding_pipeline = MagicMock()
    retriever = JobRetrieverService(
        embedding_pipeline=embedding_pipeline,
        vector_store=None,
    )

    with pytest.raises(
        JobRetrieverError,
        match="JobRetrieverService requires a configured vector_store",
    ):
        retriever.retrieve(job_id="persisted-uuid", job_posting=sample_job_posting)

    embedding_pipeline.generate_embeddings.assert_not_called()
