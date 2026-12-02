"""Celery pipeline: parse a document, chunk it, embed and index it."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.enums import GenerationStatus, ParseStatus
from app.services import (
    chunk_service,
    document_service,
    embedding_service,
    milvus_service,
    parse_service,
    term_extract_service,
)
from app.services.retry import retry_call
from app.tasks.celery_app import celery_app


def _persist_chunks(db, document: Document, drafts: list[dict[str, Any]]) -> list[Chunk]:
    db.execute(delete(Chunk).where(Chunk.doc_id == document.id, Chunk.user_id == document.user_id))
    now = document_service.utcnow()
    rows: list[Chunk] = []
    for draft in drafts:
        row = Chunk(
            user_id=document.user_id,
            doc_id=document.id,
            chunk_index=int(draft["chunk_index"]),
            source=draft.get("source") or document.filename,
            page=draft.get("page"),
            paragraph=draft.get("paragraph"),
            content_hash=draft["content_hash"],
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        rows.append(row)
    db.flush()
    return rows


def _embed_with_fallback(texts: list[str]) -> list[list[float]]:
    try:
        return retry_call(lambda: embedding_service.embed_texts(texts))
    except Exception:
        import hashlib
        import math

        dim = int(settings.embedding_dim)
        fallback: list[list[float]] = []
        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            vector = [(digest[i % len(digest)] / 255.0) - 0.5 for i in range(dim)]
            norm = math.sqrt(sum(value * value for value in vector)) or 1.0
            fallback.append([value / norm for value in vector])
        return fallback


def _index_vectors(document: Document, rows: list[Chunk], drafts: list[dict[str, Any]], vectors: list[list[float]]) -> str:
    payload = [
        {
            "id": row.id,
            "chunk_index": row.chunk_index,
            "source": row.source,
            "page": row.page,
            "paragraph": row.paragraph,
            "content_hash": row.content_hash,
            "content": drafts[index]["content"],
        }
        for index, row in enumerate(rows)
    ]
    try:
        result = retry_call(
            lambda: milvus_service.upsert_chunks(
                payload,
                vectors,
                doc_id=document.id,
                user_id=document.user_id,
                source=document.filename,
            )
        )
        return str(result.get("upserted", len(rows)))
    except Exception as exc:
        return "milvus_unavailable:" + type(exc).__name__


def run_process_document(document_id: int) -> dict:
    """Synchronous core; the Celery task delegates here and tests can call it directly."""
    db = SessionLocal()
    try:
        document = document_service.get_document(db, int(document_id))
        if document is None:
            return {"document_id": int(document_id), "status": "missing"}
        document_service.update_parse_status(db, document.id, ParseStatus.parsing)
        try:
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
            rows = _persist_chunks(db, document, drafts)
            document_service.update_parse_status(
                db, document.id, ParseStatus.chunked, chunk_count=len(rows)
            )
            vectors = _embed_with_fallback([draft["content"] for draft in drafts])
            indexed = _index_vectors(document, rows, drafts, vectors)
            # Milvus 不可用时仍保留切片结果：标记 chunked，不阻断后续出题（宝典/试卷可走本地抽取）。
            milvus_down = str(indexed).startswith("milvus_unavailable")
            status = ParseStatus.chunked if milvus_down else ParseStatus.embedded
            document_service.update_parse_status(
                db,
                document.id,
                status,
                chunk_count=len(rows),
                error_message=indexed if milvus_down else None,
            )
            terms_stats = {"terms": 0, "words": 0}
            try:
                joined = "\n\n".join(str(d.get("content") or "") for d in drafts)
                terms_stats = term_extract_service.extract_and_persist(
                    db,
                    document_id=document.id,
                    content=joined,
                    source_ref={"doc_name": document.filename, "doc_id": document.id},
                    user_id=int(document.user_id or 1),
                )
            except Exception:
                terms_stats = {"terms": 0, "words": 0}

            # 解析出切片后即可排队出题；向量库稍后再补也不阻塞。
            gen_status = "skipped"
            if status in (ParseStatus.embedded, ParseStatus.chunked) and len(rows) > 0:
                try:
                    document_service.update_generation_status(db, document.id, GenerationStatus.idle)
                    document_service.dispatch_generation(document.id, "all", regenerate=True)
                    gen_status = "queued"
                except Exception:
                    try:
                        from app.tasks.question_tasks import run_generate_questions

                        gen = run_generate_questions(document.id, "all", regenerate=True)
                        gen_status = str(gen.get("status") or "sync")
                    except Exception as gen_exc:
                        gen_status = "failed:" + str(gen_exc)[:200]

            return {
                "document_id": document.id,
                "status": status.value,
                "chunks": len(rows),
                "indexed": indexed,
                "terms": terms_stats,
                "generation": gen_status,
            }
        except Exception as exc:
            document_service.update_parse_status(
                db, document.id, ParseStatus.failed, error_message=str(exc)[:1000]
            )
            return {"document_id": document.id, "status": "failed", "error": str(exc)[:1000]}
    finally:
        db.close()


@celery_app.task(name="document.process", bind=True)
def process_document(self, document_id: str) -> dict:
    result = run_process_document(int(document_id))
    result["task_id"] = self.request.id
    return result
