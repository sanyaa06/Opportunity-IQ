"""Tests for job description indexing with mocked Gemini and Qdrant."""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock

import pytest
from qdrant_client.http import models

from app.models.job import JobPosting
from app.repositories.job_repository import RepositoryError
from app.services.job_indexer import JobIndexerService


class FakeVectorStore:
    def __init__(self, *, exists: bool = True, vector_size: int = 2, distance: models.Distance = models.Distance.COSINE):
        self.exists = exists
        self.vector_size = vector_size
        self.distance = distance
        self.upserts = []
        self.deletes = []
        self.created_collections = []

    def collection_exists(self, collection_name: str):
        return self.exists

    def get_collection(self, collection_name: str):
        return type("CollectionInfo", (), {"config": type("Config", (), {"params": type("Params", (), {"vectors": type("Vectors", (), {"size": self.vector_size, "distance": self.distance})()})()})()})()

    def create_collection(self, collection_name: str, vectors_config: models.VectorParams):
        self.created_collections.append((collection_name, vectors_config))
        self.exists = True
        self.vector_size = vectors_config.size
        self.distance = vectors_config.distance

    def upsert(self, collection_name: str, points: list[dict[str, object]]):
        self.upserts.append((collection_name, points))

    def delete(self, collection_name: str, filter: dict[str, str]):
        self.deletes.append((collection_name, filter))


@pytest.fixture
def sample_job_posting():
    return JobPosting(
        job_id="job-1",
        title="Data Scientist",
        company_name="AI Labs",
        location="Remote",
        raw_description="Summary: Build ML systems.\nResponsibilities: Ship models.",
        source_info={
            "platform": "naukri",
            "external_job_id": "job-1",
            "original_url": "https://example.com/job-1",
        },
    )


def test_missing_collection_is_created_before_upsert(sample_job_posting):
    vector_store = FakeVectorStore(exists=False, vector_size=4)
    chunker = MagicMock()
    chunker.chunk_text.return_value = [{"section": "body", "text": "Build ML systems.", "metadata": {}}]
    embedding_pipeline = MagicMock()
    embedding_pipeline.generate_embeddings.return_value = [[0.1, 0.2, 0.3, 0.4]]

    indexer = JobIndexerService(
        chunker=chunker,
        embedding_pipeline=embedding_pipeline,
        vector_store=vector_store,
        collection_name="job_chunks",
    )

    points = indexer.index_job("job-1", sample_job_posting)

    assert len(points) == 1
    assert vector_store.created_collections == [("job_chunks", models.VectorParams(size=4, distance=models.Distance.COSINE))]
    assert vector_store.upserts[0][0] == "job_chunks"


def test_created_collection_uses_generated_embedding_dimension(sample_job_posting):
    vector_store = FakeVectorStore(exists=False, vector_size=4)
    chunker = MagicMock()
    chunker.chunk_text.return_value = [{"section": "body", "text": "Build ML systems.", "metadata": {}}]
    embedding_pipeline = MagicMock()
    embedding_pipeline.generate_embeddings.return_value = [[0.1, 0.2, 0.3, 0.4, 0.5]]

    indexer = JobIndexerService(
        chunker=chunker,
        embedding_pipeline=embedding_pipeline,
        vector_store=vector_store,
        collection_name="job_chunks",
    )

    indexer.index_job("job-1", sample_job_posting)

    created = vector_store.created_collections[0][1]
    assert created.size == 5
    assert created.distance == models.Distance.COSINE


def test_existing_collection_is_not_recreated(sample_job_posting):
    vector_store = FakeVectorStore(exists=True, vector_size=2)
    chunker = MagicMock()
    chunker.chunk_text.return_value = [{"section": "body", "text": "Build ML systems.", "metadata": {}}]
    embedding_pipeline = MagicMock()
    embedding_pipeline.generate_embeddings.return_value = [[0.1, 0.2]]

    indexer = JobIndexerService(
        chunker=chunker,
        embedding_pipeline=embedding_pipeline,
        vector_store=vector_store,
        collection_name="job_chunks",
    )

    indexer.index_job("job-1", sample_job_posting)

    assert vector_store.created_collections == []
    assert vector_store.upserts[0][0] == "job_chunks"


def test_dimension_mismatch_on_existing_collection_raises_clear_error(sample_job_posting):
    vector_store = FakeVectorStore(exists=True, vector_size=2)
    chunker = MagicMock()
    chunker.chunk_text.return_value = [{"section": "body", "text": "Build ML systems.", "metadata": {}}]
    embedding_pipeline = MagicMock()
    embedding_pipeline.generate_embeddings.return_value = [[0.1, 0.2, 0.3]]

    indexer = JobIndexerService(
        chunker=chunker,
        embedding_pipeline=embedding_pipeline,
        vector_store=vector_store,
        collection_name="job_chunks",
    )

    with pytest.raises(ValueError, match="already exists with vector size 2.*generated embeddings have size 3"):
        indexer.index_job("job-1", sample_job_posting)


def test_job_indexer_point_ids_are_valid_qdrant_uuids(sample_job_posting):
    vector_store = FakeVectorStore()
    chunker = MagicMock()
    chunker.chunk_text.return_value = [
        {"section": "summary", "text": "Build ML systems.", "metadata": {}},
        {"section": "responsibilities", "text": "Ship models.", "metadata": {}},
    ]
    embedding_pipeline = MagicMock()
    embedding_pipeline.generate_embeddings.return_value = [[0.1, 0.2], [0.3, 0.4]]

    indexer = JobIndexerService(
        chunker=chunker,
        embedding_pipeline=embedding_pipeline,
        vector_store=vector_store,
        collection_name="job_chunks",
    )

    points = indexer.index_job("job-1", sample_job_posting)

    assert len(points) == 2
    for point in points:
        parsed = uuid.UUID(str(point["id"]))
        assert str(parsed) == str(point["id"])


def test_job_indexer_point_ids_are_deterministic_and_unique_by_chunk(sample_job_posting):
    chunker = MagicMock()
    chunker.chunk_text.return_value = [
        {"section": "summary", "text": "Build ML systems.", "metadata": {}},
        {"section": "responsibilities", "text": "Ship models.", "metadata": {}},
    ]
    embedding_pipeline = MagicMock()
    embedding_pipeline.generate_embeddings.return_value = [[0.1, 0.2], [0.3, 0.4]]

    indexer = JobIndexerService(
        chunker=chunker,
        embedding_pipeline=embedding_pipeline,
        vector_store=FakeVectorStore(),
        collection_name="job_chunks",
    )

    first_points = indexer.index_job("job-1", sample_job_posting)
    second_points = indexer.index_job("job-1", sample_job_posting)

    assert first_points[0]["id"] == second_points[0]["id"]
    assert first_points[1]["id"] == second_points[1]["id"]
    assert first_points[0]["id"] != first_points[1]["id"]


def test_job_indexer_reindexes_idempotently_and_preserves_payload_metadata(sample_job_posting):
    vector_store = FakeVectorStore()
    chunker = MagicMock()
    chunker.chunk_text.return_value = [{"section": "body", "text": "Updated text.", "metadata": {}}]
    embedding_pipeline = MagicMock()
    embedding_pipeline.generate_embeddings.return_value = [[9.9, 9.9]]

    indexer = JobIndexerService(
        chunker=chunker,
        embedding_pipeline=embedding_pipeline,
        vector_store=vector_store,
        collection_name="job_chunks",
    )

    first_points = indexer.index_job("job-1", sample_job_posting)
    second_points = indexer.index_job("job-1", sample_job_posting)

    assert first_points == second_points
    point = first_points[0]
    assert point["payload"]["job_id"] == "job-1"
    assert point["payload"]["company"] == "AI Labs"
    assert point["payload"]["title"] == "Data Scientist"
    assert point["payload"]["section"] == "body"
    assert "chunk_hash" in point["payload"]
    assert point["payload"]["chunk_hash"]
    uuid.UUID(str(point["id"]))


def test_job_indexer_chunks_and_upserts(sample_job_posting):
    vector_store = FakeVectorStore()
    chunker = MagicMock()
    chunker.chunk_text.return_value = [
        {"section": "summary", "text": "Build ML systems.", "metadata": {}},
        {"section": "responsibilities", "text": "Ship models.", "metadata": {}},
    ]
    embedding_pipeline = MagicMock()
    embedding_pipeline.generate_embeddings.return_value = [[0.1, 0.2], [0.3, 0.4]]

    indexer = JobIndexerService(
        chunker=chunker,
        embedding_pipeline=embedding_pipeline,
        vector_store=vector_store,
        collection_name="job_chunks",
    )

    points = indexer.index_job("job-1", sample_job_posting)

    assert len(points) == 2
    assert vector_store.upserts[0][0] == "job_chunks"
    assert vector_store.upserts[0][1][0]["payload"]["job_id"] == "job-1"
    assert vector_store.upserts[0][1][0]["payload"]["section"] == "summary"
    chunker.chunk_text.assert_called_once()
    embedding_pipeline.generate_embeddings.assert_called_once_with(["Build ML systems.", "Ship models."])


def test_job_indexer_updates_vectors(sample_job_posting):
    vector_store = FakeVectorStore()
    chunker = MagicMock()
    chunker.chunk_text.return_value = [{"section": "body", "text": "Updated text.", "metadata": {}}]
    embedding_pipeline = MagicMock()
    embedding_pipeline.generate_embeddings.return_value = [[9.9, 9.9]]

    indexer = JobIndexerService(
        chunker=chunker,
        embedding_pipeline=embedding_pipeline,
        vector_store=vector_store,
        collection_name="job_chunks",
    )

    points = indexer.index_job("job-1", sample_job_posting)

    assert len(points) == 1
    assert vector_store.upserts[0][1][0]["vector"] == [9.9, 9.9]


def test_job_indexer_deletes_vectors(sample_job_posting):
    vector_store = FakeVectorStore()
    indexer = JobIndexerService(
        chunker=MagicMock(),
        embedding_pipeline=MagicMock(),
        vector_store=vector_store,
        collection_name="job_chunks",
    )

    deleted = indexer.delete_job_vectors("job-1")

    assert deleted is True
    assert vector_store.deletes == [("job_chunks", {"job_id": "job-1"})]


def test_job_indexer_invoked_once_after_persistence(sample_job_posting):
    mock_repo = MagicMock()
    mock_repo.find_by_canonical_url.return_value = None
    mock_repo.find_by_provider_id.return_value = None
    mock_repo.save = MagicMock()
    indexer = MagicMock()
    indexer.index_job = MagicMock()

    from app.services.job_storage import JobStorageService

    service = JobStorageService(repository=mock_repo, indexer=indexer)
    service.store_job(sample_job_posting)

    assert indexer.index_job.call_count == 1


def test_job_indexer_propagates_exception(sample_job_posting):
    mock_repo = MagicMock()
    mock_repo.find_by_canonical_url.return_value = None
    mock_repo.find_by_provider_id.return_value = None
    mock_repo.save.side_effect = RepositoryError("DB down")
    indexer = MagicMock()
    indexer.index_job = MagicMock()

    from app.services.job_storage import JobStorageService, JobStorageError

    service = JobStorageService(repository=mock_repo, indexer=indexer)
    with pytest.raises(JobStorageError, match="Repository operation failed during storage"):
        service.store_job(sample_job_posting)

    indexer.index_job.assert_not_called()
