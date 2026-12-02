"""Locate a question's original passage inside a document body."""

from __future__ import annotations

import re
from typing import Any

# Keep in sync with qa_extract_service patterns.
_NUMBERED_Q = re.compile(r"^\*\*(\d+)\.\s*(.+?)\*\*\s*$", re.MULTILINE)
_PLAIN_Q = re.compile(r"^(\d+)[\.、]\s*(.+\？|\S.+[?？])\s*$", re.MULTILINE)
_SECTION = re.compile(r"^##\s+(.+)$", re.MULTILINE)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", "", (text or "").strip().casefold())


def _iter_questions(content: str) -> list[re.Match[str]]:
    matches = list(_NUMBERED_Q.finditer(content))
    if len(matches) < 3:
        matches = list(_PLAIN_Q.finditer(content))
    return matches


def section_at(content: str, pos: int) -> str | None:
    last = None
    for match in _SECTION.finditer(content):
        if match.start() > pos:
            break
        last = (match.group(1) or "").strip()
    return last


def locate_passage(
    content: str,
    *,
    stem: str | None = None,
    qa_no: int | str | None = None,
    excerpt: str | None = None,
    context_radius: int = 1,
) -> dict[str, Any] | None:
    """Find the Q&A / text window that matches stem / qa_no / excerpt."""
    text = content or ""
    if not text.strip():
        return None

    matches = _iter_questions(text)
    hit_idx: int | None = None

    if qa_no is not None and str(qa_no).strip() != "" and matches:
        want = str(qa_no).strip()
        for i, match in enumerate(matches):
            if str(match.group(1)).strip() == want:
                hit_idx = i
                break

    if hit_idx is None and stem:
        needle = _normalize(stem)
        if needle and matches:
            for i, match in enumerate(matches):
                if needle in _normalize(match.group(2) or "") or _normalize(match.group(2) or "") in needle:
                    hit_idx = i
                    break
        if hit_idx is None and needle:
            raw_pos = text.casefold().find(stem.strip().casefold())
            if raw_pos < 0:
                # Try loose: first 12 chars of stem
                short = stem.strip()[:12]
                if short:
                    raw_pos = text.casefold().find(short.casefold())
            if raw_pos >= 0 and matches:
                hit_idx = min(
                    range(len(matches)),
                    key=lambda i: abs(matches[i].start() - raw_pos),
                )
            elif raw_pos >= 0:
                start = max(0, raw_pos - 120)
                end = min(len(text), raw_pos + max(len(stem), 80) + 600)
                snippet = text[start:end].strip()
                return {
                    "mode": "text",
                    "section": section_at(text, raw_pos),
                    "qa_no": None,
                    "stem": stem,
                    "chunks": [
                        {
                            "chunk_index": 0,
                            "page": None,
                            "paragraph": None,
                            "qa_no": None,
                            "highlight": True,
                            "content": snippet,
                            "doc_name": None,
                        }
                    ],
                    "content": snippet,
                }

    if hit_idx is None and excerpt:
        needle = excerpt.strip()
        if needle:
            pos = text.find(needle[:80]) if len(needle) > 80 else text.find(needle)
            if pos < 0:
                pos = text.casefold().find(needle[:40].casefold())
            if pos >= 0 and matches:
                hit_idx = min(range(len(matches)), key=lambda i: abs(matches[i].start() - pos))
            elif pos >= 0:
                start = max(0, pos - 80)
                end = min(len(text), pos + 700)
                snippet = text[start:end].strip()
                return {
                    "mode": "excerpt",
                    "section": section_at(text, pos),
                    "qa_no": None,
                    "stem": stem,
                    "chunks": [
                        {
                            "chunk_index": 0,
                            "page": None,
                            "paragraph": None,
                            "qa_no": None,
                            "highlight": True,
                            "content": snippet,
                        }
                    ],
                    "content": snippet,
                }

    if hit_idx is None or not matches:
        return None

    radius = max(0, int(context_radius))
    start_i = max(0, hit_idx - radius)
    end_i = min(len(matches), hit_idx + radius + 1)
    chunks: list[dict[str, Any]] = []
    for i in range(start_i, end_i):
        match = matches[i]
        q_start = match.start()
        q_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[q_start:q_end].strip()
        body = re.split(r"\n(?=##\s)", body, maxsplit=1)[0].strip()
        chunks.append(
            {
                "chunk_index": i,
                "page": None,
                "paragraph": None,
                "qa_no": int(match.group(1)) if str(match.group(1)).isdigit() else match.group(1),
                "stem": (match.group(2) or "").strip(),
                "highlight": i == hit_idx,
                "content": body,
                "section": section_at(text, q_start),
            }
        )

    center = matches[hit_idx]
    return {
        "mode": "qa",
        "section": section_at(text, center.start()),
        "qa_no": int(center.group(1)) if str(center.group(1)).isdigit() else center.group(1),
        "stem": (center.group(2) or "").strip(),
        "chunks": chunks,
        "content": "\n\n".join(c["content"] for c in chunks),
    }
