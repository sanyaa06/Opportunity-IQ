"""
Tests for chunking, embeddings pipeline, and Qdrant retrieval engine stubs.
"""

import pytest
from app.rag.chunking import DocumentChunker
from app.rag.embeddings import EmbeddingsPipeline
from app.rag.retrieval import RetrievalEngine


def test_chunker():
    chunker = DocumentChunker(chunk_size=100)
    chunks = chunker.chunk_text("Sample candidate resume text for chunking.")
    assert len(chunks) > 0
    assert "chunk_id" in chunks[0]


@pytest.mark.asyncio
async def test_embeddings_pipeline():
    pipeline = EmbeddingsPipeline()
    vectors = await pipeline.generate_embeddings(["Sample query"])
    assert len(vectors) == 1
    assert len(vectors[0]) == 768


@pytest.mark.asyncio
async def test_retrieval_engine():
    retriever = RetrievalEngine()
    results = await retriever.retrieve_relevant_chunks("Python engineer", top_k=3)
    assert len(results) > 0
    assert "score" in results[0]
