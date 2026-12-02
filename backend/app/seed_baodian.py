# -*- coding: utf-8 -*-
"""Load migrated Baodian interview questions into the in-memory API store.

The offline JSONL is produced by the Baodian migration scripts.
This module is safe to call repeatedly: it only appends ids that are not loaded yet.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

BASE = Path(os.environ.get("BAODIAN_DATA_DIR", "data/baodian"))
ANSWERS_FILE = BASE / "questions_answers.jsonl"
INDEX_FILE = BASE / "questions-index.json"
DOC_ID = 9000001
DOC_NAME = "面试宝典-全量题库"
_loaded: set[int] = set()


def _index() -> dict[int, dict[str, Any]]:
    if not INDEX_FILE.exists():
        return {}
    try:
        rows = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
        return {int(r["id"]): r for r in rows}
    except Exception:
        return {}


def _answers() -> list[dict[str, Any]]:
    if not ANSWERS_FILE.exists():
        return []
    out = []
    for line in ANSWERS_FILE.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
            if r.get("id") is not None and r.get("answer"):
                out.append(r)
        except Exception:
            continue
    return out


def make_question(qid: int, row: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    title = row.get("title") or meta.get("title") or ""
    category = meta.get("category_path") or ""
    stem = re.sub(r"^\d+-[^-]+-", "", title)
    src = {
        "doc_name": DOC_NAME,
        "doc_id": DOC_ID,
        "page": None,
        "paragraph": category or None,
        "chunk_index": str(qid),
        "excerpt": meta.get("url"),
        "origin": "baodian-interview-handbook",
    }
    answer = row["answer"]
    return {
        "id": qid,
        "user_id": 1,
        "doc_id": DOC_ID,
        "chunk_id": str(qid),
        "type": "qa",
        "stem": stem,
        "options": None,
        "answer": answer,
        "analysis": None,
        "source_ref": src,
        "difficulty": 3,
        "is_active": True,
        "created_at": row.get("created_at") or meta.get("created_at"),
        "question_type": "qa",
        "question": stem,
        "reference_answer": answer,
        "source_page": None,
        "source_paragraph": category or None,
    }


def load_seed(docs: dict[int, dict[str, Any]], questions: dict[int, dict[str, Any]]) -> int:
    """Register the migrated document and append any newly generated answers."""
    if DOC_ID not in docs:
        docs[DOC_ID] = {
            "id": DOC_ID,
            "user_id": 1,
            "filename": DOC_NAME,
            "stored_path": "external/baodian-interview-handbook",
            "format": "md",
            "file_format": "md",
            "size_bytes": 0,
            "file_size": 0,
            "uploaded_at": "",
            "upload_time": "",
            "parse_status": "parsed",
            "generation_status": "completed",
            "chunk_count": 0,
            "error_message": None,
        }
    meta = _index()
    added = 0
    for row in _answers():
        qid = int(row["id"])
        if qid in _loaded or qid in questions:
            continue
        questions[qid] = make_question(qid, row, meta.get(qid, {}))
        _loaded.add(qid)
        added += 1
    return added
