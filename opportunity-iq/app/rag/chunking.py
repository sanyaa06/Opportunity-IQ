"""Chunking helpers for semantic text indexing."""

from __future__ import annotations

import re
from typing import Any, Dict, List


class DocumentChunker:
    """Chunk text into deterministic semantic sections with size-based fallback."""

    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 50):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def _semantic_sections(self, text: str) -> list[tuple[str, str]]:
        sections: list[tuple[str, str]] = []
        pattern = re.compile(r"(?m)^\s*(?:#+\s*)?([A-Za-z][^\n:]*)\s*:\s*$")
        lines = text.splitlines()
        current_section = "body"
        current_lines: list[str] = []

        for line in lines:
            match = pattern.match(line)
            if match:
                if current_lines:
                    sections.append((current_section, "\n".join(current_lines).strip()))
                current_section = match.group(1).strip() or "body"
                current_lines = []
                continue
            current_lines.append(line)

        if current_lines:
            sections.append((current_section, "\n".join(current_lines).strip()))

        if sections:
            return sections
        return [("body", text.strip())]

    def chunk_text(self, text: str, metadata: Dict[str, Any] | None = None) -> List[Dict[str, Any]]:
        """Split text into semantic chunks and fall back to size-based overlap."""
        sections = self._semantic_sections(text)
        chunks: list[dict[str, Any]] = []

        for section_name, section_text in sections:
            if not section_text:
                continue
            section_segments = self._fallback_chunk(section_text)
            for chunk_index, chunk_text in enumerate(section_segments):
                chunks.append(
                    {
                        "chunk_id": f"{section_name}-{chunk_index}",
                        "section": section_name,
                        "text": chunk_text,
                        "metadata": metadata or {},
                    }
                )

        if chunks:
            return chunks

        return [{"chunk_id": "chunk_0", "section": "body", "text": text[: self.chunk_size], "metadata": metadata or {}}]

    def _fallback_chunk(self, text: str) -> list[str]:
        if len(text) <= self.chunk_size:
            return [text]

        overlap = max(0, min(self.chunk_overlap, self.chunk_size // 2))
        window = self.chunk_size - overlap
        chunks: list[str] = []
        start = 0
        while start < len(text):
            end = min(start + self.chunk_size, len(text))
            chunks.append(text[start:end].strip())
            if end == len(text):
                break
            start = max(start + window, end - self.chunk_size)
        return [chunk for chunk in chunks if chunk]

