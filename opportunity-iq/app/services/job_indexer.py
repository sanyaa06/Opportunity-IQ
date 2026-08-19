"""Qdrant-backed job description indexing service."""

from __future__ import annotations

import hashlib
import logging
import uuid
from typing import Any, Iterable, Optional

from qdrant_client.http import models

from app.config import settings
from app.models.job import JobPosting
from app.rag.chunking import DocumentChunker
from app.rag.embeddings import EmbeddingsPipeline

logger = logging.getLogger(__name__)


class JobIndexerService:
    """Chunk job descriptions, embed them with Gemini, and upsert into Qdrant."""

    def __init__(
        self,
        *,
        chunker: Optional[DocumentChunker] = None,
        embedding_pipeline: Optional[EmbeddingsPipeline] = None,
        vector_store: Optional[Any] = None,
        collection_name: Optional[str] = None,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None,
        embedding_model: Optional[str] = None,
    ) -> None:
        self.chunker = chunker or DocumentChunker(
            chunk_size=chunk_size or settings.CHUNK_SIZE,
            chunk_overlap=chunk_overlap or settings.CHUNK_OVERLAP,
        )
        self.embedding_pipeline = embedding_pipeline or EmbeddingsPipeline(
            model_name=embedding_model or settings.GEMINI_EMBEDDING_MODEL,
        )
        self.vector_store = vector_store
        self.collection_name = collection_name or settings.QDRANT_COLLECTION_NAME
        self.embedding_model = embedding_model or settings.GEMINI_EMBEDDING_MODEL

    def _select_description(self, job_posting: JobPosting) -> str:
        text = getattr(job_posting, "clean_description", None) or getattr(job_posting, "raw_description", None) or ""
        return str(text).strip()

    def _resolve_vector_config(self, collection_info: Any) -> Any:
        config = getattr(collection_info, "config", None)
        params = getattr(config, "params", None)
        vectors = getattr(params, "vectors", None)
        if isinstance(vectors, dict):
            return next(iter(vectors.values()), None)
        return vectors

    def _ensure_collection_exists(self, embedding_dimension: int) -> None:
        if self.vector_store is None:
            return

        collection_exists = getattr(self.vector_store, "collection_exists", None)
        if collection_exists is None:
            logger.warning("vector_store does not support collection existence checks; skipping initialization")
            return

        if not collection_exists(self.collection_name):
            logger.info("creating missing Qdrant collection '%s' with vector size %s and COSINE distance", self.collection_name, embedding_dimension)
            self.vector_store.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=embedding_dimension,
                    distance=models.Distance.COSINE,
                ),
            )
            return

        collection_info = self.vector_store.get_collection(self.collection_name)
        vector_config = self._resolve_vector_config(collection_info)
        if vector_config is None:
            raise ValueError(
                f"Qdrant collection '{self.collection_name}' exists but has no vector configuration; "
                "cannot safely index embeddings."
            )

        configured_size = getattr(vector_config, "size", None)
        configured_distance = getattr(vector_config, "distance", None)

        if configured_size is not None and configured_size != embedding_dimension:
            raise ValueError(
                f"Qdrant collection '{self.collection_name}' already exists with vector size {configured_size}, "
                f"but generated embeddings have size {embedding_dimension}. Refusing to recreate the collection."
            )

        if configured_distance is not None and configured_distance != models.Distance.COSINE:
            raise ValueError(
                f"Qdrant collection '{self.collection_name}' already exists with distance {configured_distance}; "
                f"expected {models.Distance.COSINE}. Refusing to alter the collection."
            )

    def _make_chunk_id(self, job_id: uuid.UUID | str, section: str, chunk_index: int) -> uuid.UUID:
        raw = f"{job_id}:{section}:{chunk_index}".encode("utf-8")
        stable_hash = hashlib.sha256(raw).hexdigest()
        return uuid.uuid5(uuid.NAMESPACE_URL, stable_hash)

    def _build_points(
        self,
        job_id: uuid.UUID | str,
        provider: str,
        company: str,
        title: str,
        chunks: Iterable[dict[str, Any]],
        embeddings: list[list[float]],
    ) -> list[dict[str, Any]]:
        points: list[dict[str, Any]] = []
        for chunk_index, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            section = str(chunk.get("section") or "body")
            chunk_text = str(chunk.get("text") or chunk.get("content") or "").strip()
            stable_hash = hashlib.sha256(f"{job_id}:{section}:{chunk_index}".encode("utf-8")).hexdigest()
            point_id = self._make_chunk_id(job_id, section, chunk_index)
            points.append(
                {
                    "id": str(point_id),
                    "vector": embedding,
                    "payload": {
                        "job_id": str(job_id),
                        "provider": provider,
                        "company": company,
                        "title": title,
                        "section": section,
                        "chunk_index": chunk_index,
                        "chunk_hash": stable_hash,
                        "text": chunk_text,
                    },
                }
            )
        return points

    def index_job(self, job_id: uuid.UUID | str, job_posting: JobPosting) -> list[dict[str, Any]]:
        """Index one job posting description into the configured Qdrant collection."""
        description_text = self._select_description(job_posting)
        if not description_text:
            logger.info("job index skipped: no description")
            return []

        chunks = self.chunker.chunk_text(description_text, metadata={"job_id": str(job_id)})
        if not chunks:
            logger.info("job index skipped: no chunks produced")
            return []

        embeddings = self.embedding_pipeline.generate_embeddings([chunk["text"] for chunk in chunks])
        if not embeddings:
            logger.info("job index skipped: no embeddings generated")
            return []

        embedding_dimension = len(embeddings[0])
        self._ensure_collection_exists(embedding_dimension)

        points = self._build_points(
            job_id=job_id,
            provider=str(job_posting.source_info.platform.value),
            company=str(job_posting.company_name),
            title=str(job_posting.title),
            chunks=chunks,
            embeddings=embeddings,
        )

        self.vector_store.upsert(collection_name=self.collection_name, points=points)
        logger.info("job vectors upserted")
        return points

    def delete_job_vectors(self, job_id: uuid.UUID | str) -> bool:
        """Delete all vector points associated with a permanently removed job."""
        if self.vector_store is None:
            return False
        self.vector_store.delete(collection_name=self.collection_name, filter={"job_id": str(job_id)})
        logger.info("job vectors deleted")
        return True
