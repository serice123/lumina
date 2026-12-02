"""Document text extraction for supported upload formats."""

from __future__ import annotations

from pathlib import Path

from app.services.document_service import normalize_suffix

MEDIA_SUFFIXES = {"png", "jpg", "jpeg", "mp4", "mov"}


def parse_document_file(path: str | Path, filename: str | None = None) -> tuple[str, list[int | None]]:
    """Return (text, page_markers). Page markers align with Milvus page metadata."""
    source = Path(path)
    suffix = normalize_suffix(filename or source.name)
    if suffix in MEDIA_SUFFIXES:
        return "", [None]
    if not source.exists():
        return "", [None]
    if suffix in {"md", "markdown", "txt"}:
        return source.read_text(encoding="utf-8", errors="replace"), [None]
    if suffix == "pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(source))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(pages), list(range(1, len(pages) + 1))
    if suffix == "docx":
        from docx import Document as DocxDocument

        doc = DocxDocument(str(source))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        return "\n\n".join(paragraphs), [None]
    return "", [None]


def extract_page_text(path: str | Path, filename: str | None = None) -> list[tuple[int | None, str]]:
    """Return (page, text) tuples so page metadata survives chunking."""
    text, markers = parse_document_file(path, filename)
    if len(markers) <= 1:
        return [(markers[0] if markers else None, text)] if text else []
    blocks = text.split("\n\n")
    return [(markers[i] if i < len(markers) else None, block) for i, block in enumerate(blocks) if block.strip()]
