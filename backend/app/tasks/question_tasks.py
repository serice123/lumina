"""Celery pipeline: retrieve context, generate questions and persist them."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.enums import GenerationStatus, QuestionType
from app.services import document_service, embedding_service, llm_service, milvus_service, question_service
from app.services.retry import retry_call
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)

_TYPE_ALIASES = {"fill": QuestionType.fill_blank.value, "qa": QuestionType.qa.value, "choice": QuestionType.choice.value}
_VALID_TYPES = {QuestionType.qa.value, QuestionType.fill_blank.value, QuestionType.choice.value}


def _normalize_types(question_type: str) -> list[str]:
    value = (question_type or "all").strip().lower()
    value = _TYPE_ALIASES.get(value, value)
    if value == "all":
        # Prefer Q&A pairs; still produce a few fill/choice for practice variety.
        return [QuestionType.qa.value, QuestionType.fill_blank.value, QuestionType.choice.value]
    return [value] if value in _VALID_TYPES else [QuestionType.qa.value]


def _load_chunk_texts(document: Document) -> dict[int, str]:
    try:
        from app.services import chunk_service, parse_service

        blocks = parse_service.extract_page_text(document.stored_path, document.filename)
        drafts: list[dict[str, Any]] = []
        for page, text in blocks:
            drafts.extend(
                chunk_service.chunk_document_text(
                    text,
                    source=document.filename,
                    page=page,
                )
            )
        return {
            int(draft["chunk_index"]): str(draft.get("content") or "")
            for draft in drafts
            if draft.get("content")
        }
    except Exception:
        return {}


def _fetch_context(db, document: Document, limit: int = 12) -> list[dict[str, Any]]:
    rows = list(
        db.scalars(
            select(Chunk)
            .where(Chunk.doc_id == document.id, Chunk.user_id == document.user_id)
            .order_by(Chunk.chunk_index.asc())
        )
    )
    text_cache = _load_chunk_texts(document)
    context: list[dict[str, Any]] = []
    for row in rows:
        content = (text_cache.get(row.chunk_index) or "").strip()
        if len(content) < 40:
            continue
        context.append(
            {
                "chunk_id": row.id,
                "content": content[:4000],
                "source_ref": {
                    "doc_name": document.filename,
                    "page": row.page,
                    "paragraph": row.paragraph,
                    "chunk_index": row.chunk_index,
                },
            }
        )
        if len(context) >= max(1, int(limit)):
            break

    if context:
        return context

    # Fallback: Milvus hits when local re-parse failed.
    try:
        vector = retry_call(lambda: embedding_service.embed_query(document.filename))
        hits = retry_call(
            lambda: milvus_service.search(vector, limit=limit, doc_id=document.id, user_id=document.user_id)
        )
        for hit in hits:
            idx = int(hit.get("chunk_index") or 0)
            content = (text_cache.get(idx) or "").strip()
            if len(content) < 40:
                continue
            context.append(
                {
                    "chunk_id": hit["id"],
                    "content": content[:4000],
                    "source_ref": {
                        "doc_name": hit.get("source") or document.filename,
                        "page": hit.get("page", -1),
                        "paragraph": hit.get("paragraph", -1),
                        "chunk_index": idx,
                    },
                }
            )
    except Exception:
        logger.warning("failed to load chunk context, fallback to full text", exc_info=True)
    return context


def _full_document_text(document: Document, context: list[dict[str, Any]]) -> str:
    texts = _load_chunk_texts(document)
    if texts:
        return "\n\n".join(texts[k] for k in sorted(texts))
    return "\n\n".join(str(c.get("content") or "") for c in context)


def run_generate_questions(document_id: int, question_type: str = "all", regenerate: bool = False) -> dict:
    db = SessionLocal()
    try:
        document = document_service.get_document(db, int(document_id))
        if document is None:
            return {"document_id": int(document_id), "status": "missing"}
        if document.generation_status == GenerationStatus.generating.value and not regenerate:
            return {"document_id": document.id, "status": "already_generating"}
        document_service.update_generation_status(db, document.id, GenerationStatus.generating)

        context = _fetch_context(db, document, limit=64)
        full_text = _full_document_text(document, context)
        if not full_text.strip() and not context:
            document_service.update_generation_status(
                db, document.id, GenerationStatus.failed, error_message="文档没有可用正文切片，无法生成题目"
            )
            return {"document_id": document.id, "status": "failed", "error": "no_context", "created": 0}

        all_rows: list[dict[str, Any]] = []
        types = _normalize_types(question_type)
        mode = "llm"

        # Prefer deterministic extract when the file is already a Q&A handbook.
        try:
            from app.services import qa_extract_service

            if QuestionType.qa.value in types and qa_extract_service.looks_like_qa_handbook(full_text):
                default_chunk = int(context[0]["chunk_id"]) if context else 0
                extracted = qa_extract_service.extract_qa_pairs(
                    full_text,
                    source_ref={"doc_name": document.filename, "doc_id": document.id},
                    chunk_id=default_chunk,
                )
                if len(extracted) >= 5:
                    all_rows = extracted
                    mode = "qa_extract"
        except Exception:
            all_rows = []

        if not all_rows:
            # Fallback: LLM generate from a lean set of chunks.
            mode = "llm"
            lean = context[:8] if context else []
            cursor = 0
            for item in lean:
                chunk_jobs: list[tuple[str, int]] = []
                if QuestionType.qa.value in types:
                    chunk_jobs.append((QuestionType.qa.value, 2))
                if cursor < 3 and QuestionType.fill_blank.value in types:
                    chunk_jobs.append((QuestionType.fill_blank.value, 1))
                if cursor < 2 and QuestionType.choice.value in types:
                    chunk_jobs.append((QuestionType.choice.value, 1))
                cursor += 1
            # Stop early if user paused.
            db.refresh(document)
            if document.generation_status == GenerationStatus.paused.value:
                document_service.update_generation_status(
                    db, document.id, GenerationStatus.paused, error_message="已暂停生成"
                )
                return {
                    "document_id": document.id,
                    "status": GenerationStatus.paused.value,
                    "created": 0,
                    "mode": mode,
                }
            for qtype, count in chunk_jobs:
                try:
                    questions = retry_call(
                        lambda q=qtype, c=item, n=count: llm_service.generate_questions(
                            content=c["content"],
                            question_type=q,
                            count=n,
                            source_ref=c["source_ref"],
                        )
                    )
                except Exception:
                    questions = []
                for question in questions:
                        normalized = dict(question)
                        stem = str(normalized.get("stem") or "").strip()
                        answer = str(normalized.get("answer") or "").strip()
                        if not stem or not answer:
                            continue
                        if "占位题" in str(normalized.get("analysis") or ""):
                            continue
                        if stem in {"什么是 ReAct 模式？", "下面哪个组件负责保存稠密向量？"}:
                            continue
                        if "硅基流动接口" in stem:
                            continue
                        normalized["chunk_id"] = item["chunk_id"]
                        normalized["type"] = qtype
                        normalized["source_ref"] = normalized.get("source_ref") or item["source_ref"]
                        all_rows.append(normalized)

        if not all_rows:
            document_service.update_generation_status(
                db, document.id, GenerationStatus.failed, error_message="未能从文档提取或生成有效题目"
            )
            return {"document_id": document.id, "status": "failed", "error": "empty_generation", "created": 0}

        # Always replace this document's previous questions with freshly generated ones.
        created = question_service.replace_document_questions(
            db, document.id, all_rows, user_id=document.user_id
        )

        # Extract terms/words from the whole document against handbook lexicon.
        try:
            from app.services import term_extract_service

            term_extract_service.extract_and_persist(
                db,
                document_id=document.id,
                content=full_text,
                source_ref={"doc_name": document.filename, "doc_id": document.id},
                user_id=int(document.user_id or 1),
            )
        except Exception:
            logger.warning("term extraction failed for document %s", document.id, exc_info=True)

        document_service.update_generation_status(
            db,
            document.id,
            GenerationStatus.completed,
            error_message=None,
            generation_mode=mode,
        )
        return {
            "document_id": document.id,
            "question_type": question_type,
            "status": GenerationStatus.completed.value,
            "created": created,
            "context_chunks": len(context),
            "mode": mode,
        }
    except Exception as exc:
        document_service.update_generation_status(
            db, int(document_id), GenerationStatus.failed, error_message=str(exc)[:1000]
        )
        return {"document_id": int(document_id), "status": "failed", "error": str(exc)[:1000]}
    finally:
        db.close()


def pause_generation(document_id: int) -> dict:
    db = SessionLocal()
    try:
        document_service.update_generation_status(db, int(document_id), GenerationStatus.paused)
        return {"document_id": int(document_id), "status": GenerationStatus.paused.value}
    finally:
        db.close()


@celery_app.task(name="question.generate", bind=True)
def generate_questions(self, document_id: str, question_type: str = "all", regenerate: bool = False) -> dict:
    db = SessionLocal()
    try:
        document = document_service.get_document(db, int(document_id))
        if document is not None and document.generation_status == GenerationStatus.paused.value:
            return {
                "document_id": int(document_id),
                "status": GenerationStatus.paused.value,
                "task_id": self.request.id,
                "created": 0,
            }
    finally:
        db.close()
    result = run_generate_questions(int(document_id), question_type, regenerate=True)
    result["task_id"] = self.request.id
    return result
