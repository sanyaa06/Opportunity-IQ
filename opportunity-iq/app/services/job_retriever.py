"""Retrieval service for Qdrant-backed job description context."""

from __future__ import annotations

import logging
import uuid
from typing import Any, Optional

from qdrant_client.http import models

from app.config import settings
from app.models.job import JobPosting
from app.rag.embeddings import EmbeddingsPipeline

logger = logging.getLogger(__name__)


class JobRetrieverError(Exception):
    """Raised when job-context retrieval fails."""


class JobRetrieverService:
    """Build a retrieval query, embed it, and search Qdrant for top-k job chunks."""

    def __init__(
        self,
        *,
        embedding_pipeline: Optional[EmbeddingsPipeline] = None,
        vector_store: Optional[Any] = None,
        collection_name: Optional[str] = None,
        top_k: Optional[int] = None,
        score_threshold: Optional[float] = None,
        embedding_model: Optional[str] = None,
    ) -> None:
        self.embedding_pipeline = embedding_pipeline or EmbeddingsPipeline(
            model_name=embedding_model or settings.GEMINI_EMBEDDING_MODEL,
        )
        self.vector_store = vector_store
        self.collection_name = collection_name or settings.QDRANT_COLLECTION_NAME
        self.top_k = top_k or settings.TOP_K_CHUNKS
        self.score_threshold = score_threshold or settings.RETRIEVAL_SCORE_THRESHOLD

    def _build_query(self, job_posting: JobPosting) -> str:
        text = job_posting.clean_description or job_posting.raw_description
        return str(text).strip()

    def retrieve(
        self,
        *,
        job_id: uuid.UUID | str,
        job_posting: JobPosting,
    ) -> list[dict[str, Any]]:
        """Retrieve the top-k semantically relevant chunks for a persisted job."""
        if self.vector_store is None:
            raise JobRetrieverError(
                "JobRetrieverService requires a configured vector_store"
            )
        logger.info("retrieval started")
        try:
            query_text = self._build_query(job_posting)
            embedding_vectors = self.embedding_pipeline.generate_embeddings([query_text])
            query_vector = embedding_vectors[0]
            results = self.vector_store.search(
                collection_name=self.collection_name,
                query_vector=query_vector,
                query_filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="job_id",
                            match=models.MatchValue(value=str(job_id)),
                        )
                    ]
                ),
                limit=self.top_k,
                score_threshold=self.score_threshold,
            )
            ordered = sorted(
                results,
                key=lambda point: float(point.score),
                reverse=True,
            )
            normalized = [
                {
                    "score": float(point.score),
                    "payload": dict(point.payload or {}),
                }
                for point in ordered
            ]
            logger.info("chunks retrieved: %s", len(normalized))
            logger.info("retrieval completed")
            return normalized
        except Exception as exc:
            raise JobRetrieverError("Failed to retrieve job context") from exc
