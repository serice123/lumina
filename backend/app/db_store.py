# -*- coding: utf-8 -*-
"""Bridge between SQLAlchemy MySQL tables and the API layer's in-memory dicts.

The API router keeps dict-shaped records for fast reads. This module hydrates those
dicts from the real database at startup and writes changes back after mutations,
so the web app always shows persisted data while the router code stays simple.
"""
from __future__ import annotations

import logging
import os
import threading
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from app.core.database import SessionLocal

logger = logging.getLogger(__name__)
from app.models.document import Document
from app.models.question import Question
from app.models.term import Term
from app.models.word import Word
from app.models.answer import AnswerRecord
from app.models.wrong import WrongItem
from app.models.chunk import Chunk
from app.models.term_weakness import TermWeakness
from app.models.generation_task import GenerationTask

_SCHEMA_READY = False
_DB_LOCK = threading.RLock()


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _test_mode() -> bool:
    return os.environ.get("STUDY_REVIEW_TEST_MODE") == "1"


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif value is None:
        parsed = datetime.now()
    else:
        try:
            parsed = datetime.fromisoformat(str(value))
        except ValueError:
            parsed = datetime.now()
    if parsed.tzinfo is not None:
        parsed = parsed.replace(tzinfo=None)
    return parsed


def ensure_schema() -> None:
    """Best-effort additive columns for older MySQL installs."""
    global _SCHEMA_READY
    if _SCHEMA_READY or _test_mode():
        return
    db = SessionLocal()
    try:
        try:
            db.execute(text("ALTER TABLE documents ADD COLUMN generation_mode VARCHAR(32) NULL"))
            db.commit()
        except Exception:
            db.rollback()
        _SCHEMA_READY = True
    finally:
        db.close()


def question_to_dict(q: Question, doc_names: dict[int, str]) -> dict[str, Any]:
    qtype = q.type
    ref = dict(q.source_ref_json or {})
    doc_name = doc_names.get(q.doc_id) or ref.get("doc_name") or "示例文档"
    origin = ref.get("origin")
    # Do not invent page=1 / paragraph=1 for handbook extracts; do not treat DB chunk row id as chunk_index.
    page = ref.get("page")
    paragraph = ref.get("paragraph")
    chunk_index = ref.get("chunk_index")
    if origin != "qa_extract":
        if page is None:
            page = 1
        if paragraph is None:
            paragraph = 1
        if chunk_index is None and q.chunk_id not in (None, 0):
            # Legacy LLM questions sometimes stored real chunk_index in chunk_id.
            chunk_index = q.chunk_id
    src = {
        "doc_name": doc_name,
        "page": page,
        "paragraph": paragraph,
        "doc_id": q.doc_id,
        "chunk_index": chunk_index,
        "source": ref.get("source") or ref.get("url"),
        "excerpt": ref.get("excerpt") or (q.stem if origin == "qa_extract" else None),
        "origin": origin,
        "qa_no": ref.get("qa_no"),
        "section": ref.get("section"),
    }
    answer = q.answer or ""
    return {
        "id": q.id,
        "user_id": q.user_id,
        "doc_id": q.doc_id,
        "chunk_id": q.chunk_id,
        "type": qtype,
        "stem": q.stem,
        "options": q.options_json,
        "answer": answer,
        "analysis": q.analysis or "关键点见参考答案。",
        "source_ref": src,
        "difficulty": q.difficulty or 3,
        "is_active": bool(q.is_active),
        "knowledge_category": q.knowledge_category,
        "mastered": bool(getattr(q, "mastered", False)),
        "created_at": _iso(q.created_at) or now_iso(),
        "question_type": qtype,
        "question": q.stem,
        "reference_answer": answer,
        "source_page": page,
        "source_paragraph": paragraph,
    }


def doc_to_dict(d: Document, *, question_count: int = 0) -> dict[str, Any]:
    return {
        "id": d.id,
        "user_id": d.user_id,
        "filename": d.filename,
        "stored_path": d.stored_path,
        "format": d.format,
        "size_bytes": d.size_bytes,
        "uploaded_at": _iso(d.uploaded_at) or now_iso(),
        "study_time": _iso(getattr(d, "study_time", None)),
        "parse_status": d.parse_status,
        "generation_status": d.generation_status,
        "generation_mode": getattr(d, "generation_mode", None),
        "chunk_count": d.chunk_count,
        "question_count": int(question_count or 0),
        "error_message": d.error_message,
        "updated_at": _iso(getattr(d, "updated_at", None)),
    }


def load_from_db(routes_module: Any) -> int:
    """Hydrate the router's module-level dicts from MySQL. Returns question count."""
    if _test_mode():
        return 0
    with _DB_LOCK:
        return _load_from_db_unlocked(routes_module)


def _load_from_db_unlocked(routes_module: Any) -> int:
    ensure_schema()
    db = SessionLocal()
    try:
        docs = db.query(Document).all()
        doc_names = {d.id: d.filename for d in docs}
        questions = db.query(Question).filter(Question.is_active == True).all()  # noqa: E712
        # 答题记录可能指向已软删题目；题型/文档映射要用全量，避免统计出现「未知题型」
        all_questions = db.query(Question.id, Question.doc_id, Question.type).all()
        terms = db.query(Term).all()
        words = db.query(Word).all()
        answers = db.query(AnswerRecord).all()
        wrongs = db.query(WrongItem).all()
        q_counts = Counter(int(q.doc_id) for q in questions)

        # Drop wrong items whose question is gone / inactive.
        active_qids = {q.id for q in questions}

        routes_module.DOCS.clear()
        routes_module.QUESTIONS.clear()
        routes_module.TERMS.clear()
        routes_module.WORDS.clear()
        routes_module.ANSWERS.clear()
        routes_module.WRONG_ITEMS.clear()

        for d in docs:
            routes_module.DOCS[d.id] = doc_to_dict(d, question_count=q_counts.get(d.id, 0))
        for q in questions:
            routes_module.QUESTIONS[q.id] = question_to_dict(q, doc_names)
        for t in terms:
            ref = dict(t.source_ref_json or {})
            routes_module.TERMS[t.id] = {
                "id": t.id, "user_id": t.user_id, "doc_id": t.doc_id,
                "name": t.name, "definition": t.definition,
                "explanation": t.definition,
                "source_ref": ref,
                "source_name": ref.get("doc_name"),
                "source_locator": ref.get("page"),
                "created_at": _iso(t.created_at) or now_iso(),
            }
        for w in words:
            routes_module.WORDS[w.id] = {
                "id": w.id, "user_id": w.user_id, "doc_id": w.doc_id,
                "word": w.word, "phonetic": w.phonetic, "meaning": w.meaning,
                "explanation": w.explanation,
                "audio_url": "/api/words/" + str(w.id) + "/audio",
                "audio_path": w.audio_path,
                "created_at": _iso(w.created_at) or now_iso(),
            }
        doc_map = {int(q.id): int(q.doc_id) for q in all_questions}
        type_map = {int(q.id): q.type for q in all_questions}
        for a in answers:
            # Keep answer history even if question was soft-deleted.
            routes_module.ANSWERS[a.id] = {
                "id": a.id, "user_id": a.user_id, "question_id": a.question_id,
                "doc_id": doc_map.get(a.question_id),
                "type": type_map.get(a.question_id),
                "user_answer": a.user_answer, "voice_input": bool(a.voice_input),
                "score": a.score, "is_correct": bool(a.is_correct),
                "feedback": a.feedback_json or {},
                "answered_at": _iso(a.answered_at) or now_iso(),
            }
        for w in wrongs:
            if w.question_id not in active_qids:
                continue
            routes_module.WRONG_ITEMS[w.id] = {
                "id": w.id, "user_id": w.user_id, "question_id": w.question_id,
                "wrong_count": w.wrong_count, "stage": w.stage,
                "next_review_at": _iso(w.next_review_at) or now_iso(),
                "mastered": bool(w.mastered),
                "last_wrong_at": _iso(w.last_wrong_at) or now_iso(),
            }
        return len(routes_module.QUESTIONS)
    finally:
        db.close()


def sync_from_db(routes_module: Any) -> None:
    """Upsert current in-memory dicts into MySQL. Never infer deletes from missing memory keys."""
    if _test_mode():
        return
    with _DB_LOCK:
        _sync_from_db_unlocked(routes_module)


def _sync_from_db_unlocked(routes_module: Any) -> None:
    ensure_schema()
    db = SessionLocal()
    now_ts = datetime.now()
    try:
        for did, d in routes_module.DOCS.items():
            row = db.get(Document, did)
            if row is None:
                row = Document(id=did)
                db.add(row)
            row.filename = d["filename"]
            row.stored_path = d.get("stored_path") or ""
            row.format = d.get("format") or "md"
            row.size_bytes = int(d.get("size_bytes") or 0)
            row.uploaded_at = _dt(d.get("uploaded_at"))
            study_raw = d.get("study_time")
            row.study_time = _dt(study_raw) if study_raw else None
            row.parse_status = d.get("parse_status") or "uploaded"
            row.generation_status = d.get("generation_status") or "idle"
            row.chunk_count = int(d.get("chunk_count") or 0)
            row.error_message = d.get("error_message")
            if "generation_mode" in d:
                try:
                    row.generation_mode = d.get("generation_mode")
                except Exception:
                    logger.warning("failed to set generation_mode for document %s", qid, exc_info=True)
            row.user_id = int(d.get("user_id") or 1)
            row.created_at = row.created_at or now_ts
            row.updated_at = now_ts

        for qid, q in routes_module.QUESTIONS.items():
            row = db.get(Question, qid)
            if row is None:
                chunk_value = q.get("chunk_id") or qid
                try:
                    chunk_id = int(chunk_value)
                except (TypeError, ValueError):
                    chunk_id = int(qid)
                row = Question(id=qid, chunk_id=chunk_id)
                db.add(row)
            row.doc_id = int(q["doc_id"])
            row.type = q["type"]
            row.stem = q["stem"]
            row.options_json = q.get("options")
            row.answer = q.get("answer") or ""
            row.analysis = q.get("analysis")
            source_ref = dict(q.get("source_ref") or {})
            row.source_ref_json = source_ref
            row.difficulty = q.get("difficulty")
            row.is_active = bool(q.get("is_active", True))
            row.knowledge_category = (str(q.get("knowledge_category")).strip() or None) if q.get("knowledge_category") not in (None, "") else None
            row.mastered = bool(q.get("mastered", False))
            row.user_id = int(q.get("user_id") or 1)
            row.created_at = row.created_at or now_ts
            row.updated_at = now_ts

        for aid, a in routes_module.ANSWERS.items():
            row = db.get(AnswerRecord, aid)
            if row is None:
                row = AnswerRecord(id=aid)
                db.add(row)
            row.question_id = int(a["question_id"])
            row.user_answer = a.get("user_answer") or ""
            row.voice_input = bool(a.get("voice_input"))
            row.score = a.get("score")
            row.is_correct = bool(a.get("is_correct"))
            row.feedback_json = a.get("feedback") or {}
            row.answered_at = _dt(a.get("answered_at"))
            row.created_at = row.created_at or row.answered_at or now_ts
            row.user_id = int(a.get("user_id") or 1)

        for wid, w in routes_module.WRONG_ITEMS.items():
            row = db.get(WrongItem, wid)
            if row is None:
                row = WrongItem(id=wid)
                db.add(row)
            row.question_id = int(w["question_id"])
            row.wrong_count = int(w.get("wrong_count") or 1)
            row.stage = w.get("stage") or "stage_1"
            row.next_review_at = _dt(w.get("next_review_at"))
            row.mastered = bool(w.get("mastered"))
            row.last_wrong_at = _dt(w.get("last_wrong_at"))
            row.updated_at = now_ts
            row.created_at = row.created_at or row.last_wrong_at or now_ts
            row.user_id = int(w.get("user_id") or 1)

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def delete_wrong_item(wrong_id: int) -> None:
    """Explicitly delete one wrong item row. No memory-key inference."""
    if _test_mode():
        return
    with _DB_LOCK:
        _delete_wrong_item_unlocked(wrong_id)


def _delete_wrong_item_unlocked(wrong_id: int) -> None:
    db = SessionLocal()
    try:
        db.query(WrongItem).filter(WrongItem.id == int(wrong_id)).delete(synchronize_session=False)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def delete_question_cascade(question_id: int) -> None:
    """Soft-delete a question and explicitly remove its wrong/answer rows."""
    if _test_mode():
        return
    with _DB_LOCK:
        _delete_question_cascade_unlocked(question_id)


def _delete_question_cascade_unlocked(question_id: int) -> None:
    qid = int(question_id)
    db = SessionLocal()
    try:
        db.query(WrongItem).filter(WrongItem.question_id == qid).delete(synchronize_session=False)
        db.query(AnswerRecord).filter(AnswerRecord.question_id == qid).delete(synchronize_session=False)
        db.query(Question).filter(Question.id == qid).update(
            {"is_active": False, "updated_at": datetime.now()}, synchronize_session=False
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def delete_document_cascade(document_id: int) -> None:
    """Explicitly delete a document and all rows that reference it."""
    if _test_mode():
        return
    with _DB_LOCK:
        _delete_document_cascade_unlocked(document_id)


def _delete_document_cascade_unlocked(document_id: int) -> None:
    did = int(document_id)
    db = SessionLocal()
    try:
        qids = [row[0] for row in db.query(Question.id).filter(Question.doc_id == did).all()]
        if qids:
            db.query(WrongItem).filter(WrongItem.question_id.in_(qids)).delete(synchronize_session=False)
            db.query(AnswerRecord).filter(AnswerRecord.question_id.in_(qids)).delete(synchronize_session=False)
        for model in (Term, Word, Chunk, TermWeakness, GenerationTask):
            db.query(model).filter(model.doc_id == did).delete(synchronize_session=False)
        db.query(Question).filter(Question.doc_id == did).delete(synchronize_session=False)
        db.query(Document).filter(Document.id == did).delete(synchronize_session=False)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
