"""Extract existing Q&A pairs from handbook-style markdown documents."""

from __future__ import annotations

import re
from typing import Any

from app.models.enums import QuestionType

# **12. 题干？**
_NUMBERED_Q = re.compile(r"^\*\*(\d+)\.\s*(.+?)\*\*\s*$", re.MULTILINE)
# **问1：题干？** / **问：题干？** / **问1. 题干？**
_WEN_Q = re.compile(r"^\*\*问(\d*)\s*[:：.．]\s*(.+?)\*\*\s*$", re.MULTILINE)
# 1. 题干？ / 1、题干？
_PLAIN_Q = re.compile(r"^(\d+)[\.、]\s*(.+\？|\S.+[?？])\s*$", re.MULTILINE)
# 问1：题干？ / 问：题干？
_PLAIN_WEN_Q = re.compile(r"^问(\d*)\s*[:：.．]\s*(.+\？|\S.+[?？])\s*$", re.MULTILINE)
_ANSWER_PREFIX = re.compile(r"^答\s*[:：]\s*", re.MULTILINE)
_ANSWER_LINE = re.compile(r"^答\s*[:：]", re.MULTILINE)


def looks_like_qa_handbook(text: str) -> bool:
    """Heuristic: many Q lines (numbered / 问N) + 答： markers."""
    if not text or len(text) < 80:
        return False
    numbered = len(_NUMBERED_Q.findall(text)) + len(_PLAIN_Q.findall(text))
    wen = len(_WEN_Q.findall(text)) + len(_PLAIN_WEN_Q.findall(text))
    answers = len(_ANSWER_LINE.findall(text))
    return (numbered >= 5 or wen >= 5) and answers >= 5


def _collect_question_matches(content: str) -> list[re.Match[str]]:
    """Prefer the densest matching question style for this document."""
    candidates = [
        list(_NUMBERED_Q.finditer(content)),
        list(_WEN_Q.finditer(content)),
        list(_PLAIN_Q.finditer(content)),
        list(_PLAIN_WEN_Q.finditer(content)),
    ]
    best: list[re.Match[str]] = []
    for matches in candidates:
        if len(matches) > len(best):
            best = matches
    return best


def extract_qa_pairs(
    text: str,
    *,
    source_ref: dict[str, Any] | None = None,
    chunk_id: int = 0,
) -> list[dict[str, Any]]:
    """Parse continuous numbered / 问N Q&A (题干 + 答：) from markdown."""
    content = (text or "").strip()
    if not content:
        return []

    matches = _collect_question_matches(content)
    if not matches:
        return []

    base_ref = dict(source_ref or {})
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    section_re = re.compile(r"^##\s+(.+)$", re.MULTILINE)

    def _section_at(pos: int) -> str | None:
        last = None
        for sec in section_re.finditer(content):
            if sec.start() > pos:
                break
            last = (sec.group(1) or "").strip()
        return last

    for idx, match in enumerate(matches):
        stem = (match.group(2) or "").strip()
        if not stem:
            continue
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(content)
        body = content[start:end].strip()
        # Stop at next major section if answer spills (defensive).
        body = re.split(r"\n(?=##\s)", body, maxsplit=1)[0].strip()
        body = re.split(r"\n---+\s*\n", body, maxsplit=1)[0].strip()
        # Prefer the answer block after 答：; drop leading noise (sub-headings, etc.).
        ans_match = _ANSWER_PREFIX.search(body)
        if ans_match:
            answer = body[ans_match.end() :].strip()
        else:
            answer = _ANSWER_PREFIX.sub("", body, count=1).strip()
        # Drop trailing empty markdown noise
        answer = answer.strip().strip("-").strip()
        if not answer or len(answer) < 2:
            continue
        key = stem.casefold()
        if key in seen:
            continue
        seen.add(key)
        raw_no = (match.group(1) or "").strip()
        q_no = raw_no if raw_no.isdigit() else str(idx + 1)
        section = _section_at(match.start())
        ref = {
            **base_ref,
            "origin": "qa_extract",
            "qa_no": int(q_no) if str(q_no).isdigit() else q_no,
            "section": section,
            "excerpt": stem,
            # Markdown handbooks are not paged; omit fake page/paragraph.
            "page": None,
            "paragraph": None,
            "chunk_index": None,
            "char_start": match.start(),
        }
        rows.append(
            {
                "type": QuestionType.qa.value,
                "stem": stem,
                "answer": answer,
                "analysis": f"摘自原文第 {q_no} 题" + (f"（{section}）" if section else ""),
                "chunk_id": int(chunk_id or 0),
                "source_ref": ref,
                "difficulty": 2,
            }
        )
    return rows
