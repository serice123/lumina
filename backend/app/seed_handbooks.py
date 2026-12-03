# -*- coding: utf-8 -*-
"""Idempotent startup seed for bundled interview handbooks.

Reads versioned JSON/JSONL assets from app/seed_data and inserts missing rows.
Existing rows are never overwritten, so local progress and edits survive restarts.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.document import Document
from app.models.question import Question
from app.models.term import Term
from app.models.word import Word

logger = logging.getLogger(__name__)

SEED_DIR = Path(__file__).resolve().parent / "seed_data"
MANIFEST = SEED_DIR / "manifest.json"
FLAG = "STUDY_REVIEW_DISABLE_HANDBOOK_SEED"


def _test_mode() -> bool:
    return os.environ.get("STUDY_REVIEW_TEST_MODE") == "1"


def _disabled() -> bool:
    return os.environ.get(FLAG, "").strip().lower() in {"1", "true", "yes", "on"}


def _load_json(name: str) -> list[dict]:
    path = SEED_DIR / name
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return list(raw) if isinstance(raw, list) else list(raw.get("items", []))


def _load_jsonl(name: str) -> list[dict]:
    path = SEED_DIR / name
    if not path.exists():
        return []
    rows: list[dict] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _dt(value: Any, fallback: datetime) -> datetime:
    if value in (None, ""):
        return fallback
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return fallback


def load_seed() -> dict[str, int]:
    """Insert bundled documents/questions/terms/words if absent. Returns inserted counts."""
    result = {"documents": 0, "questions": 0, "terms": 0, "words": 0}
    if _test_mode() or _disabled() or not MANIFEST.exists():
        return result
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    docs = _load_json(str(manifest.get("documents_file") or "documents.json"))
    questions = _load_jsonl(str(manifest.get("questions_file") or "questions.jsonl"))
    terms = _load_jsonl(str(manifest.get("terms_file") or "terms.jsonl"))
    words = _load_jsonl(str(manifest.get("words_file") or "words.jsonl"))

    db = SessionLocal()
    now_ts = datetime.now()
    seen_terms: set[str] = set()
    seen_words: set[str] = set()
    try:
        for row in docs:
            row_id = int(row["id"])
            if db.get(Document, row_id) is None:
                db.add(Document(
                    id=row_id,
                    filename=row["filename"],
                    stored_path=row.get("stored_path") or "",
                    format=row.get("format") or "md",
                    size_bytes=int(row.get("size_bytes") or 0),
                    uploaded_at=_dt(row.get("uploaded_at"), now_ts),
                    parse_status=row.get("parse_status") or "parsed",
                    generation_status=row.get("generation_status") or "completed",
                    chunk_count=int(row.get("chunk_count") or 0),
                    error_message=row.get("error_message"),
                    user_id=int(row.get("user_id") or settings.default_user_id),
                    created_at=_dt(row.get("created_at"), now_ts),
                    updated_at=_dt(row.get("updated_at"), now_ts),
                    study_time=_dt(row.get("study_time"), now_ts) if row.get("study_time") else None,
                    generation_mode=row.get("generation_mode"),
                ))
                result["documents"] += 1
        db.flush()

        for row in questions:
            row_id = int(row["id"])
            if db.get(Question, row_id) is not None:
                continue
            db.add(Question(
                id=row_id,
                doc_id=int(row["doc_id"]),
                chunk_id=int(row.get("chunk_id") or row_id),
                type=row["type"],
                stem=row["stem"],
                options_json=row.get("options_json"),
                answer=row.get("answer") or "",
                analysis=row.get("analysis"),
                source_ref_json=row.get("source_ref_json") or {},
                difficulty=row.get("difficulty"),
                is_active=bool(row.get("is_active", True)),
                knowledge_category=row.get("knowledge_category"),
                mastered=bool(row.get("mastered", False)),
                user_id=int(row.get("user_id") or settings.default_user_id),
                created_at=_dt(row.get("created_at"), now_ts),
                updated_at=_dt(row.get("updated_at"), now_ts),
            ))
            result["questions"] += 1

        for row in terms:
            row_id = int(row["id"])
            term_name = str(row["name"])
            if term_name in seen_terms or db.get(Term, row_id) is not None:
                continue
            seen_terms.add(term_name)
            db.add(Term(
                id=row_id,
                doc_id=int(row["doc_id"]),
                name=row["name"],
                definition=row["definition"],
                source_ref_json=row.get("source_ref_json") or {},
                user_id=int(row.get("user_id") or settings.default_user_id),
                created_at=_dt(row.get("created_at"), now_ts),
                updated_at=_dt(row.get("updated_at"), now_ts),
            ))
            result["terms"] += 1

        for row in words:
            row_id = int(row["id"])
            word_name = str(row["word"])
            if word_name in seen_words or db.get(Word, row_id) is not None:
                continue
            seen_words.add(word_name)
            db.add(Word(
                id=row_id,
                doc_id=int(row["doc_id"]),
                word=row["word"],
                phonetic=row.get("phonetic"),
                meaning=row.get("meaning"),
                explanation=row.get("explanation"),
                # Audio path is local runtime state; never seed it.
                audio_path=None,
                user_id=int(row.get("user_id") or settings.default_user_id),
                created_at=_dt(row.get("created_at"), now_ts),
                updated_at=_dt(row.get("updated_at"), now_ts),
            ))
            result["words"] += 1

        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("handbook seed import failed: %s", exc, exc_info=True)
        return {key: 0 for key in result}
    finally:
        db.close()
    return result
