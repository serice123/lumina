"""Text splitting helpers aligned with the chunks table."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from app.core.config import settings


@dataclass(slots=True)
class ChunkDraft:
    chunk_index: int
    content: str
    source: str
    page: int | None = None
    paragraph: int | None = None
    content_hash: str = ""

    def as_dict(self) -> dict:
        return {
            "chunk_index": self.chunk_index,
            "content": self.content,
            "source": self.source,
            "page": self.page,
            "paragraph": self.paragraph,
            "content_hash": self.content_hash,
        }


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _window(text: str, size: int, overlap: int) -> list[str]:
    if size <= 0:
        return [text] if text else []
    windows: list[str] = []
    start = 0
    step = max(1, size - max(0, overlap))
    while start < len(text):
        windows.append(text[start : start + size])
        if start + size >= len(text):
            break
        start += step
    return windows


def split_text(
    text: str,
    *,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
    source: str = "",
    page: int | None = None,
) -> list[ChunkDraft]:
    """Split by Markdown headings first and by paragraphs second."""
    size = chunk_size if chunk_size is not None else settings.chunk_size
    overlap = chunk_overlap if chunk_overlap is not None else settings.chunk_overlap
    size = max(1, int(size))
    overlap = max(0, min(int(overlap), size - 1))
    cleaned = (text or "").replace("\r\n", "\n")
    heading_pattern = re.compile(r"(?m)(^#{1,6}\s.+$)")
    sections = [part.strip("\n") for part in heading_pattern.split(cleaned) if part.strip("\n")]
    if not sections:
        sections = [cleaned.strip("\n")] if cleaned.strip("\n") else []
    drafts: list[ChunkDraft] = []
    for section in sections:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", section) if p.strip()]
        for paragraph_index, paragraph in enumerate(paragraphs or [section]):
            for piece in _window(paragraph, size, overlap):
                if not piece.strip():
                    continue
                drafts.append(
                    ChunkDraft(
                        chunk_index=len(drafts),
                        content=piece,
                        source=source,
                        page=page,
                        paragraph=paragraph_index,
                        content_hash=_content_hash(piece),
                    )
                )
    return drafts


def chunk_document_text(
    text: str,
    *,
    source: str = "",
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
    page: int | None = None,
) -> list[dict]:
    """Pure, serializable splitting API used by tasks and tests."""
    return [
        item.as_dict()
        for item in split_text(
            text,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            source=source,
            page=page,
        )
    ]
