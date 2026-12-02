"""混合检索服务：稠密向量 + BM25 双路召回 → RRF 融合 → rerank → TopK → 原文补全。

流程对应：
1. 用户问题向量化（embed_texts）
2. 连接 Milvus（pymilvus，HNSW/COSINE）
3. chunk 路：Milvus 稠密召回 + 本地 BM25 召回；若问答集合存在，再做问答双路召回，否则跳过问答路
4. 合并候选，按 RRF 融合并截断到 rerank 候选上限
5. 调用 rerank 接口重排；失败时降级为 RRF 归一化分数
6. 取 final_k，补全问答原文依据，返回 references + contents + trace
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import threading
import time
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.core.config import settings
from app.core.database import SessionLocal

logger = logging.getLogger(__name__)
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.question import Question

_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]+")

_TEXT_CACHE: dict[tuple[str, float], dict[int, str]] = {}
_INDEX_CACHE: dict[tuple, dict[str, Any]] = {}
_QA_CACHE: dict[tuple, dict[str, Any]] = {}
_CACHE_LOCK = threading.Lock()
_QA_EMBED_LOCK = threading.Lock()
_MILVUS_COOLDOWN_SECONDS = 60.0
_milvus_down_until = 0.0


def invalidate_caches() -> None:
    """外部数据变化后清空检索语料缓存，避免返回刷新前的旧数据。"""
    with _CACHE_LOCK:
        _TEXT_CACHE.clear()
        _INDEX_CACHE.clear()
        _QA_CACHE.clear()
    try:
        from app.services.milvus_service import reset_collection_cache

        reset_collection_cache()
    except Exception:
        logger.warning("failed to reset milvus collection cache", exc_info=True)


def tokenize(text: str) -> list[str]:
    """中英文混合分词：英文/数字按下划线单词，中文按单字 + 相邻 bigram。"""
    tokens: list[str] = []
    for match in _TOKEN_RE.findall((text or "").lower()):
        if match[0].isascii():
            if len(match) >= 2:
                tokens.append(match)
            continue
        tokens.extend(match)
        tokens.extend(match[i : i + 2] for i in range(len(match) - 1))
    return tokens


class BM25:
    """轻量 BM25，零外部依赖；语料由调用方传入分词结果。"""

    def __init__(self, corpus: list[list[str]], *, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.doc_len = [len(doc) for doc in corpus]
        self.avgdl = (sum(self.doc_len) / len(corpus)) if corpus else 0.0
        self.tf: list[dict[str, int]] = []
        df: dict[str, int] = {}
        for doc in corpus:
            counts: dict[str, int] = {}
            for term in doc:
                counts[term] = counts.get(term, 0) + 1
            self.tf.append(counts)
            for term in counts:
                df[term] = df.get(term, 0) + 1
        total = len(corpus)
        self.idf = {term: math.log(1 + (total - freq + 0.5) / (freq + 0.5)) for term, freq in df.items()}

    def scores(self, query: str) -> list[float]:
        terms = set(tokenize(query))
        out: list[float] = []
        avgdl = self.avgdl or 1.0
        for index, counts in enumerate(self.tf):
            dl = self.doc_len[index] or 1
            score = 0.0
            for term in terms:
                freq = counts.get(term)
                if not freq:
                    continue
                idf = self.idf.get(term, 0.0)
                score += idf * freq * (self.k1 + 1) / (
                    freq + self.k1 * (1 - self.b + self.b * dl / avgdl)
                )
            out.append(score)
        return out


def rrf_fuse(ranked: dict[str, list[tuple[str, int]]], *, k: int = 60) -> list[dict[str, Any]]:
    """RRF 融合多路召回结果；ranked 形如 {route: [(kind, id), ...]}，按名次从 1 开始。"""
    merged: dict[tuple[str, int], dict[str, Any]] = {}
    for route, keys in ranked.items():
        for rank, key in enumerate(keys, start=1):
            entry = merged.setdefault(
                key,
                {"kind": key[0], "id": key[1], "rrf_score": 0.0, "routes": {}},
            )
            entry["rrf_score"] += 1.0 / (k + rank)
            entry["routes"][route] = rank
    return sorted(merged.values(), key=lambda item: item["rrf_score"], reverse=True)


def _normalize(scores: list[float]) -> list[float]:
    peak = max(scores) if scores else 0.0
    if peak <= 0:
        return [0.0 for _ in scores]
    return [value / peak for value in scores]


def _text_path_cache_key(stored_path: str) -> tuple[str, float] | None:
    try:
        return (stored_path, Path(stored_path).stat().st_mtime)
    except OSError:
        return None


def _chunk_texts(stored_path: str, filename: str) -> dict[int, str]:
    """按文档缓存“重新解析 + 切片”的文本，避免每次检索都解析原文件。"""
    key = _text_path_cache_key(stored_path)
    if key is None:
        return {}
    with _CACHE_LOCK:
        cached = _TEXT_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        from app.services import chunk_service, parse_service

        blocks = parse_service.extract_page_text(stored_path, filename)
        drafts: list[dict[str, Any]] = []
        for page, text in blocks:
            drafts.extend(chunk_service.chunk_document_text(text, source=filename, page=page))
        texts = {
            int(draft["chunk_index"]): str(draft.get("content") or "")
            for draft in drafts
            if draft.get("content")
        }
    except Exception:
        texts = {}
    with _CACHE_LOCK:
        if len(_TEXT_CACHE) > 64:
            _TEXT_CACHE.clear()
        _TEXT_CACHE[key] = texts
    return texts


def _chunk_corpus(user_id: int, doc_id: int | None) -> dict[str, Any]:
    """构造 chunk 语料与 BM25 索引，按文档与切片内容签名缓存。"""
    db = SessionLocal()
    try:
        doc_stmt = select(Document).where(Document.user_id == user_id)
        if doc_id is not None:
            doc_stmt = doc_stmt.where(Document.id == int(doc_id))
        docs = list(db.scalars(doc_stmt))
        if not docs:
            return {"items": [], "bm25": BM25([])}
        doc_ids = [doc.id for doc in docs]
        chunks = list(
            db.scalars(
                select(Chunk)
                .where(Chunk.user_id == user_id, Chunk.doc_id.in_(doc_ids))
                .order_by(Chunk.doc_id.asc(), Chunk.chunk_index.asc())
            )
        )
    finally:
        db.close()

    signature_parts = []
    for doc in docs:
        key = _text_path_cache_key(doc.stored_path or "")
        signature_parts.append((doc.id, key[1] if key else 0.0))
    for chunk in chunks:
        signature_parts.append((chunk.id, chunk.content_hash))
    signature = (int(user_id), doc_id, tuple(sorted(signature_parts)))
    with _CACHE_LOCK:
        cached = _INDEX_CACHE.get(signature)
    if cached is not None:
        return cached

    doc_by_id = {doc.id: doc for doc in docs}
    doc_names = {doc.id: doc.filename for doc in docs}
    items: list[dict[str, Any]] = []
    tokenized: list[list[str]] = []
    for chunk in chunks:
        doc = doc_by_id.get(chunk.doc_id)
        if doc is None:
            continue
        texts = _chunk_texts(doc.stored_path or "", doc.filename)
        content = texts.get(chunk.chunk_index, "")
        if len(content.strip()) < 10:
            continue
        items.append(
            {
                "id": int(chunk.id),
                "doc_id": int(chunk.doc_id),
                "doc_name": doc_names.get(chunk.doc_id, ""),
                "chunk_index": int(chunk.chunk_index),
                "page": chunk.page,
                "paragraph": chunk.paragraph,
                "content": content,
            }
        )
        tokenized.append(tokenize(content))
    corpus = {"items": items, "bm25": BM25(tokenized)}
    with _CACHE_LOCK:
        if len(_INDEX_CACHE) > 16:
            _INDEX_CACHE.clear()
        _INDEX_CACHE[signature] = corpus
    return corpus


def _qa_corpus(user_id: int, doc_id: int | None) -> dict[str, Any]:
    """构造问答（题库）语料与 BM25 索引；无题目时返回空语料以便跳过问答路。"""
    db = SessionLocal()
    try:
        stmt = select(Question).where(
            Question.user_id == user_id,
            Question.is_active.is_(True),
        )
        if doc_id is not None:
            stmt = stmt.where(Question.doc_id == int(doc_id))
        questions = list(db.scalars(stmt))
    finally:
        db.close()
    signature = (
        int(user_id),
        doc_id,
        tuple(sorted((q.id, q.updated_at.isoformat(timespec="seconds") if q.updated_at else "") for q in questions)),
    )
    with _CACHE_LOCK:
        cached = _QA_CACHE.get(signature)
    if cached is not None:
        return cached

    items: list[dict[str, Any]] = []
    tokenized: list[list[str]] = []
    for question in questions:
        text = f"{question.stem}\n{question.answer}".strip()
        if not text:
            continue
        source_ref = question.source_ref_json or {}
        items.append(
            {
                "id": int(question.id),
                "doc_id": int(question.doc_id or 0),
                "doc_name": str(source_ref.get("doc_name") or ""),
                "question_type": question.type,
                "stem": question.stem or "",
                "answer": question.answer or "",
                "analysis": question.analysis or "",
                "source_ref": source_ref,
                "text": text,
                "hash": hashlib.sha1(text.encode("utf-8")).hexdigest(),
            }
        )
        tokenized.append(tokenize(text))
    corpus = {"items": items, "bm25": BM25(tokenized)}
    with _CACHE_LOCK:
        if len(_QA_CACHE) > 16:
            _QA_CACHE.clear()
        _QA_CACHE[signature] = corpus
    return corpus


def _qa_vectors(items: list[dict[str, Any]]) -> dict[int, list[float]] | None:
    """读取/构建问答向量缓存；失败返回 None，由调用方降级为纯 BM25。"""
    if not settings.enable_qa_dense or not items:
        return None
    if len(items) > int(settings.qa_dense_max_items):
        return None
    path = Path(settings.qa_embeddings_path)
    store: dict[str, Any] = {}
    try:
        if path.exists():
            store = json.loads(path.read_text(encoding="utf-8")).get("items", {})
    except Exception:
        store = {}
    missing = [
        item
        for item in items
        if str(item["id"]) not in store or store[str(item["id"])].get("hash") != item["hash"]
    ]
    if missing:
        with _QA_EMBED_LOCK:
            try:
                from app.services import embedding_service

                texts = [item["text"][:1000] for item in missing]
                vectors: list[list[float]] = []
                for start in range(0, len(texts), 32):
                    vectors.extend(embedding_service.embed_texts(texts[start : start + 32]))
            except Exception:
                return None
            for item, vector in zip(missing, vectors):
                store[str(item["id"])] = {"hash": item["hash"], "vector": vector}
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                payload = {"model": settings.embedding_model, "items": store}
                path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            except Exception:
                logger.warning("failed to persist embedding cache to %s", path, exc_info=True)
    return {
        item["id"]: [float(x) for x in store[str(item["id"])]["vector"]]
        for item in items
        if str(item["id"]) in store
    }


def _cosine(query_vector: list[float], vector: list[float]) -> float:
    return sum(a * b for a, b in zip(query_vector, vector))


def _rerank(
    query: str,
    candidates: list[dict[str, Any]],
    texts: dict[tuple[str, int], str],
) -> tuple[list[dict[str, Any]] | None, str]:
    """调用硅基流动 rerank 接口；返回 (重排结果, 状态)。失败时状态为降级原因。"""
    if not settings.enable_rerank:
        return None, "disabled"
    if not settings.siliconflow_api_key:
        return None, "no_api_key"
    if not candidates:
        return [], "empty"
    documents = [texts.get((item["kind"], item["id"]), "")[:2000] for item in candidates]
    try:
        import httpx

        response = httpx.post(
            settings.siliconflow_base_url.rstrip("/") + "/rerank",
            headers={"Authorization": f"Bearer {settings.siliconflow_api_key}"},
            json={
                "model": settings.rerank_model,
                "query": query,
                "documents": documents,
                "top_n": min(len(candidates), int(settings.retrieval_rerank_top_n)),
                "return_documents": False,
            },
            timeout=float(settings.rerank_timeout),
        )
        response.raise_for_status()
        results = response.json().get("results") or []
    except Exception as exc:
        return None, f"degraded:{type(exc).__name__}"
    ranked: list[dict[str, Any]] = []
    for row in results:
        index = int(row.get("index", -1))
        if 0 <= index < len(candidates):
            item = dict(candidates[index])
            item["score"] = float(row.get("relevance_score") or 0.0)
            item["rerank_score"] = item["score"]
            ranked.append(item)
    if not ranked:
        return None, "degraded:empty_result"
    ranked.sort(key=lambda item: item["score"], reverse=True)
    return ranked, "ok"


def hybrid_search(
    query: str,
    *,
    user_id: int = settings.default_user_id,
    doc_id: int | None = None,
    top_k: int | None = None,
    dense_k: int | None = None,
    bm25_k: int | None = None,
) -> dict[str, Any]:
    """执行一次完整混合检索，返回命中、引用与链路 trace。"""
    started = time.perf_counter()
    question = (query or "").strip()
    final_k = max(1, min(int(top_k or settings.retrieval_final_k), 10))
    dense_limit = max(final_k, int(dense_k or settings.retrieval_dense_top_k))
    bm25_limit = max(final_k, int(bm25_k or settings.retrieval_bm25_top_k))
    trace: dict[str, Any] = {"steps": [], "errors": []}

    def mark(step: str, **extra: Any) -> None:
        record = {"step": step, "ms": round((time.perf_counter() - started) * 1000, 1)}
        record.update(extra)
        trace["steps"].append(record)

    if not question:
        return {"ok": False, "message": "查询不能为空", "hits": [], "references": [], "trace": trace}

    # 1. 问题向量化
    vector: list[float] | None = None
    try:
        from app.services import embedding_service

        vector = embedding_service.embed_query(question)
        mark("embed_texts", ok=True, dim=len(vector))
    except Exception as exc:
        trace["errors"].append(f"embed_failed:{exc}")
        mark("embed_texts", ok=False)

    ranked: dict[str, list[tuple[str, int]]] = {}
    chunk_corpus = _chunk_corpus(user_id, doc_id)
    chunk_items = chunk_corpus["items"]
    chunk_bm25: BM25 = chunk_corpus["bm25"]
    chunk_index = {(item["doc_id"], item["chunk_index"]): item for item in chunk_items}
    texts: dict[tuple[str, int], str] = {
        ("chunk", item["id"]): item["content"] for item in chunk_items
    }

    # 2. chunk 稠密召回（Milvus）
    dense_scores: dict[tuple[str, int], float] = {}
    if vector:
        global _milvus_down_until
        if time.monotonic() < _milvus_down_until:
            mark("chunk_dense", ok=False, reason="cooldown")
        else:
            try:
                from app.services import milvus_service

                hits = milvus_service.search(vector, limit=dense_limit, doc_id=doc_id, user_id=user_id)
                ordered = []
                for hit in hits:
                    item = chunk_index.get((int(hit.get("doc_id") or 0), int(hit.get("chunk_index") or 0)))
                    if not item:
                        continue
                    key = ("chunk", item["id"])
                    dense_scores[key] = float(hit.get("score") or 0.0)
                    ordered.append(key)
                ranked["chunk_dense"] = ordered
                mark("chunk_dense", ok=True, count=len(ordered))
            except Exception as exc:
                _milvus_down_until = time.monotonic() + _MILVUS_COOLDOWN_SECONDS
                trace["errors"].append(f"milvus_failed:{exc}")
                mark("chunk_dense", ok=False)

    # 3. chunk BM25 召回
    chunk_bm25_scores: list[float] = []
    if chunk_items:
        chunk_bm25_scores = chunk_bm25.scores(question)
        order = sorted(range(len(chunk_items)), key=lambda i: chunk_bm25_scores[i], reverse=True)[:bm25_limit]
        ordered = [("chunk", chunk_items[i]["id"]) for i in order if chunk_bm25_scores[i] > 0]
        for i in order:
            key = ("chunk", chunk_items[i]["id"])
            texts.setdefault(key, chunk_items[i]["content"])
            dense_scores.setdefault(key, 0.0)
        ranked["chunk_bm25"] = ordered
        mark("chunk_bm25", ok=True, count=len(ordered))
    else:
        ranked["chunk_bm25"] = []
        mark("chunk_bm25", ok=True, count=0)

    # 4. 问答集合存在时做问答双路召回，否则跳过
    qa_corpus = _qa_corpus(user_id, doc_id)
    qa_items = qa_corpus["items"]
    qa_lookup = {item["id"]: item for item in qa_items}
    if qa_items:
        qa_scores = qa_corpus["bm25"].scores(question)
        order = sorted(range(len(qa_items)), key=lambda i: qa_scores[i], reverse=True)[:bm25_limit]
        ranked["qa_bm25"] = [("qa", qa_items[i]["id"]) for i in order if qa_scores[i] > 0]
        for item in qa_items:
            texts.setdefault(("qa", item["id"]), item["text"])
        mark("qa_bm25", ok=True, count=len(ranked["qa_bm25"]))

        qa_vectors = _qa_vectors(qa_items)
        if vector and qa_vectors:
            scored = [
                (("qa", qid), _cosine(vector, qa_vectors[qid]))
                for qid in qa_vectors
                if qid in qa_lookup
            ]
            scored.sort(key=lambda pair: pair[1], reverse=True)
            ranked["qa_dense"] = [key for key, score in scored[:dense_limit] if score > 0]
            for key, score in scored:
                dense_scores.setdefault(key, float(score))
            mark("qa_dense", ok=True, count=len(ranked["qa_dense"]))
        else:
            mark("qa_dense", ok=False, reason="no_index")
    else:
        mark("skip_qa", ok=True, reason="no_questions")

    # 5. RRF 融合 + 截断
    candidates = rrf_fuse(ranked, k=int(settings.rrf_k))
    chunk_bm25_by_id = {
        chunk_items[i]["id"]: chunk_bm25_scores[i]
        for i in range(len(chunk_items))
        if i < len(chunk_bm25_scores)
    }
    for item in candidates:
        key = (item["kind"], item["id"])
        item["dense_score"] = dense_scores.get(key)
        item["bm25_score"] = chunk_bm25_by_id.get(item["id"]) if item["kind"] == "chunk" else None
    runner_limit = max(final_k, int(settings.retrieval_rerank_top_n))
    candidates = candidates[:runner_limit]
    mark("rrf_merge", ok=True, count=len(candidates))

    # 6. rerank；失败降级 RRF 归一化
    reranked, rerank_status = _rerank(question, candidates, texts)
    if reranked is None:
        normalized = _normalize([item["rrf_score"] for item in candidates])
        for item, score in zip(candidates, normalized):
            item["score"] = round(score, 6)
        final = candidates
    else:
        final = reranked
    mark("rerank", ok=rerank_status == "ok", status=rerank_status)

    # 7. 取 final_k 并补全原文/问答依据
    hits: list[dict[str, Any]] = []
    references: list[dict[str, Any]] = []
    for item in final[:final_k]:
        key = (item["kind"], item["id"])
        base = {
            "kind": item["kind"],
            "id": int(item["id"]),
            "score": round(float(item.get("score") or item.get("rrf_score") or 0.0), 6),
            "rrf_score": round(float(item.get("rrf_score") or 0.0), 6),
            "dense_score": item.get("dense_score"),
            "bm25_score": item.get("bm25_score"),
            "routes": item.get("routes", {}),
        }
        if item["kind"] == "chunk":
            source = next((row for row in chunk_items if row["id"] == item["id"]), None)
            if not source:
                continue
            base.update(
                {
                    "doc_id": source["doc_id"],
                    "doc_name": source["doc_name"],
                    "chunk_index": source["chunk_index"],
                    "page": source["page"],
                    "paragraph": source["paragraph"],
                    "content": source["content"][:1200],
                }
            )
            references.append(
                {
                    "kind": "chunk",
                    "doc_id": source["doc_id"],
                    "doc_name": source["doc_name"],
                    "page": source["page"],
                    "paragraph": source["paragraph"],
                    "chunk_index": source["chunk_index"],
                }
            )
        else:
            source = qa_lookup.get(item["id"])
            if not source:
                continue
            source_ref = source.get("source_ref") or {}
            base.update(
                {
                    "question_id": source["id"],
                    "question_type": source["question_type"],
                    "doc_id": source["doc_id"],
                    "doc_name": source["doc_name"],
                    "stem": source["stem"],
                    "content": source["answer"][:1200],
                    "quote": source["answer"][:1200],
                    "analysis": (source["analysis"] or "")[:800],
                    "page": source_ref.get("page"),
                    "paragraph": source_ref.get("paragraph"),
                }
            )
            references.append(
                {
                    "kind": "qa",
                    "question_id": source["id"],
                    "doc_name": source["doc_name"],
                    "page": source_ref.get("page"),
                    "paragraph": source_ref.get("paragraph"),
                }
            )
        texts.setdefault(key, base.get("content", ""))
        hits.append(base)

    trace["total_ms"] = round((time.perf_counter() - started) * 1000, 1)
    trace["routes"] = {name: len(keys) for name, keys in ranked.items()}
    return {
        "ok": True,
        "query": question,
        "hits": hits,
        "references": references,
        "trace": trace,
    }
