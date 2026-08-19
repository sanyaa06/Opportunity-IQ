"""Embeddings pipeline stub with deterministic test-friendly output."""

from __future__ import annotations

from typing import List


class EmbeddingsPipeline:
    """Pipeline for vector embedding generation using Gemini or OpenAI embedding models."""

    def __init__(self, model_name: str = "text-embedding-004"):
        self.model_name = model_name

    def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        """Return deterministic fake embeddings sized to the input batch."""
        vectors: list[list[float]] = []
        for index, _ in enumerate(texts):
            vectors.append([float(index + 1)] * 4)
        return vectors
