"""分层 API 路由：严格对齐 docs/OpenSpec规范.md 与 Captain 端点契约。

统一响应包 {code, message, data}，业务错误码 1001-1008。
服务层（t2）未就绪时采用进程内占位存储，保证 pytest / 前端 build 通过；
服务层就绪后可将占位 CRUD 替换为 service 调用，端点路径与响应结构保持不变。
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

logger = logging.getLogger(__name__)

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response

from app.core.config import settings
from app.seed_handbooks import load_seed as load_handbook_seed
from app.db_store import (
    load_from_db,
    sync_from_db,
    delete_wrong_item,
    delete_question_cascade,
    delete_document_cascade,
)

api_router = APIRouter(prefix="/api")

_ERROR_HTTP: dict[int, int] = {
    1001: 400,
    1002: 404,
    1003: 409,
    1004: 413,
    1005: 415,
    1006: 429,
    1007: 422,
    1008: 500,
}
_ERROR_MSG: dict[int, str] = {
    1001: "参数校验失败",
    1002: "资源不存在",
    1003: "文档状态冲突",
    1004: "文件过大",
    1005: "不支持的文件格式",
    1006: "生成任务并发上限",
    1007: "外部模型调用失败",
    1008: "内部错误",
}

ALLOWED_EXTS = {".md", ".pdf", ".docx", ".png", ".jpg", ".jpeg", ".mp4", ".txt"}
QUESTION_TYPES = {"qa", "fill_blank", "choice"}
GROUP_BY = {"doc", "type", "category", "term"}
TYPE_LABELS = {"qa": "问答", "fill_blank": "填空", "choice": "选择"}
_BAODIAN_DIR_RE = re.compile(r"/baodian[^/]*/([^/]+)/", re.IGNORECASE)
_LEADING_INDEX_RE = re.compile(r"^\d+-")


def type_label(value: str | None) -> str:
    if value is None or value == "":
        return "题目已删除"
    return TYPE_LABELS.get(str(value), str(value))


def category_from_source_url(url: str | None) -> str | None:
    """从面试宝典 URL 抽主题目录，如 …/01-Python/xxx.html → Python。"""
    if not url:
        return None
    path = unquote(urlparse(str(url)).path)
    match = _BAODIAN_DIR_RE.search(path)
    if match:
        folder = match.group(1)
    else:
        parts = [part for part in path.split("/") if part]
        if len(parts) < 2 or not parts[-1].lower().endswith((".html", ".htm", ".md")):
            return None
        folder = parts[-2]
    folder = _LEADING_INDEX_RE.sub("", folder).strip()
    return folder or None


def question_topic(question: dict | None) -> str:
    """题目复习侧栏主题，按可靠度降级：

    1. 已写入的 knowledge_category
    2. 宝典 URL 目录（Python / Linux …）
    3. source_ref.category
    4. source_ref.section（如「一、LangChain 入门基础」）
    5. 题干/答案关键词启发式
    6. 文档名 → 未分类
    """
    if not question:
        return "未分类"
    if question.get("knowledge_category"):
        return str(question["knowledge_category"])
    src = question.get("source_ref") or {}
    from_url = category_from_source_url(src.get("source") or src.get("url"))
    if from_url:
        return from_url
    if src.get("category") not in (None, ""):
        return str(src.get("category"))
    if src.get("section") not in (None, ""):
        return str(src.get("section"))
    try:
        from app.services.knowledge_tag import infer_knowledge_category

        inferred = infer_knowledge_category(
            question.get("stem"),
            question.get("answer"),
            question.get("analysis"),
            src.get("section"),
            src.get("doc_name"),
        )
        if inferred and inferred != "未分类":
            return inferred
    except Exception:
        logger.warning("infer_knowledge_category failed, falling back", exc_info=True)
    doc_name = src.get("doc_name") or question.get("source_name")
    if doc_name not in (None, ""):
        return str(doc_name)
    return "未分类"


_CN_DIGIT = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
_TOPIC_ORDER_RE = re.compile(
    r"^(?:第)?([一二三四五六七八九十百零〇两\d]+)[、.．节章部]"
    r"|^(\d+)[\.、．]"
)


def _cn_numeral_to_int(raw: str) -> int | None:
    """中文数字（含十一/二十）或阿拉伯数字 → int。"""
    s = (raw or "").strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    total = 0
    num = 0
    for ch in s:
        if ch in _CN_DIGIT:
            num = _CN_DIGIT[ch]
        elif ch == "十":
            total += (num or 1) * 10
            num = 0
        elif ch == "百":
            total += (num or 1) * 100
            num = 0
        else:
            return None
    return total + num


def topic_sort_key(name: str) -> tuple:
    """侧栏主题排序：有章节号的按序号，其余按名称，「未分类」垫底。"""
    text = str(name or "").strip()
    if text in ("", "未分类"):
        return (2, 10**9, text)
    m = _TOPIC_ORDER_RE.match(text)
    if m:
        raw = m.group(1) or m.group(2) or ""
        n = _cn_numeral_to_int(raw)
        if n is not None:
            return (0, n, text)
    return (1, 0, text)


def topic_kind(name: str) -> str:
    """section=试卷章节序号；category=知识分类；uncategorized=未分类。"""
    group = topic_sort_key(name)[0]
    if group == 0:
        return "section"
    if group == 2:
        return "uncategorized"
    return "category"


def backfill_question_topics(*, only_empty: bool = True) -> dict[str, int]:
    """把识别出的主题写回 knowledge_category，供筛选/侧栏稳定使用。"""
    load_from_db(sys.modules[__name__])
    updated = 0
    skipped = 0
    for q in QUESTIONS.values():
        existing = str(q.get("knowledge_category") or "").strip()
        if only_empty and existing:
            skipped += 1
            continue
        probe = dict(q)
        probe["knowledge_category"] = None
        topic = question_topic(probe)
        if not topic or topic == "未分类":
            skipped += 1
            continue
        if existing == topic:
            skipped += 1
            continue
        q["knowledge_category"] = topic
        updated += 1
    if updated:
        sync_from_db(sys.modules[__name__])
    return {"updated": updated, "skipped": skipped, "total": len(QUESTIONS)}


def question_category(question: dict | None) -> str:
    """薄弱点/分类统计展示名：显式分类 → 章节 → 宝典目录 → 文档名 → 未分类。"""
    if not question:
        return "题目已删除"
    category = question.get("knowledge_category")
    if category:
        return str(category)
    src = question.get("source_ref") or {}
    for key in ("category", "section"):
        value = src.get(key)
        if value not in (None, ""):
            return str(value)
    from_url = category_from_source_url(src.get("source") or src.get("url"))
    if from_url:
        return from_url
    doc_name = src.get("doc_name") or question.get("source_name")
    if doc_name not in (None, ""):
        return str(doc_name)
    # 不用 paragraph 数字当分类名（会出现「1」这种脏分组）
    return "未分类"


def ok(data: Any = None, message: str = "ok") -> dict:
    return {"code": 0, "message": message, "data": data}


def err(code: int, message: str | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=_ERROR_HTTP.get(code, 500),
        content={"code": code, "message": message or _ERROR_MSG.get(code, "内部错误"), "data": None},
    )


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def next_id(store: dict) -> int:
    return max(store.keys(), default=0) + 1


def _redis_ready() -> bool:
    try:
        import redis

        client = redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1)
        return bool(client.ping())
    except Exception:
        return False


def _start_document_parse(document_id: int) -> dict | None:
    """Queue parse via Celery when Redis is healthy; otherwise run synchronously."""
    from app.services import document_service
    from app.tasks.document_tasks import run_process_document

    doc = DOCS.get(document_id)
    if doc is None:
        return None
    if _redis_ready():
        try:
            document_service.dispatch_parse(document_id)
            doc["parse_status"] = "parsing"
            DOCS[document_id] = doc
            sync_from_db(sys.modules[__name__])
            return doc
        except Exception:
            logger.warning("dispatch_parse failed for document %s, running sync", document_id, exc_info=True)
    run_process_document(document_id)
    load_from_db(sys.modules[__name__])
    return DOCS.get(document_id)


# ---------- 进程内占位存储（服务层就绪后替换） ----------
DOCS: dict[int, dict] = {}
QUESTIONS: dict[int, dict] = {}
ANSWERS: dict[int, dict] = {}
WRONG_ITEMS: dict[int, dict] = {}
TERMS: dict[int, dict] = {}
WORDS: dict[int, dict] = {}
UPLOAD_DIR = Path("data/uploads")

SEED_QUESTIONS = [
    ("qa", "什么是 ReAct 模式？", "ReAct 将推理与行动结合，模型先推理再调用工具，再观察结果。"),
    ("fill_blank", "LangChain 通过自定义 ______ 接入硅基流动接口。", "模型提供方（Model Provider）"),
    ("choice", "下面哪个组件负责保存稠密向量？", "B. Milvus"),
]


def make_question(qid: int, doc_id: int, qtype: str, stem: str, answer: str, page: int = 1,
                  options: list[str] | None = None, analysis: str | None = None,
                  knowledge_category: str | None = None) -> dict:
    doc_name = DOCS.get(doc_id, {}).get("filename", "示例文档")
    src = {
        "doc_name": doc_name,
        "page": page,
        "paragraph": 1,
    }
    if options is None and qtype == "choice":
        options = ["A. MySQL", "B. Milvus", "C. Vue", "D. Redis"]
    return {
        "id": qid,
        "user_id": settings.default_user_id,
        "doc_id": doc_id,
        "chunk_id": "doc_" + str(doc_id) + "_chunk_" + str(page),
        "type": qtype,
        "stem": stem,
        "options": options,
        "answer": answer,
        "analysis": analysis or "关键点见参考答案。",
        "source_ref": src,
        "difficulty": 3,
        "is_active": True,
        "knowledge_category": knowledge_category,
        "mastered": False,
        "created_at": now_iso(),
        # 前端兼容别名
        "question_type": qtype,
        "question": stem,
        "reference_answer": answer,
        "source_page": page,
        "source_paragraph": "示例段落",
    }


def generate_questions(doc_id: int, rebuild: bool = False) -> None:
    """Deprecated seed helper — real generation goes through Celery/LLM."""
    _start_document_generate(doc_id, rebuild=True)


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = datetime.strptime(text[:10], "%Y-%m-%d")
        except ValueError:
            return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def _day_start(value: datetime) -> datetime:
    return value.replace(hour=0, minute=0, second=0, microsecond=0)


def _resolve_study_range(preset: str | None, start: str | None, end: str | None) -> tuple[datetime | None, datetime | None, bool]:
    """Return (start, end_exclusive, uncategorized_only)."""
    now = datetime.now()
    today = _day_start(now)
    key = (preset or "").strip().lower()
    if key in ("", "all", "none"):
        if start or end:
            begin = _parse_datetime(start)
            finish = _parse_datetime(end)
            if finish is not None:
                finish = _day_start(finish) + timedelta(days=1)
            return begin, finish, False
        return None, None, False
    if key in ("unset", "uncategorized", "未归类"):
        return None, None, True
    if key == "today":
        return today, today + timedelta(days=1), False
    if key == "this_week":
        begin = today - timedelta(days=today.weekday())
        return begin, begin + timedelta(days=7), False
    if key == "last_week":
        begin = today - timedelta(days=today.weekday() + 7)
        return begin, begin + timedelta(days=7), False
    if key == "this_month":
        begin = today.replace(day=1)
        if begin.month == 12:
            finish = begin.replace(year=begin.year + 1, month=1)
        else:
            finish = begin.replace(month=begin.month + 1)
        return begin, finish, False
    if key == "last_month":
        this_month = today.replace(day=1)
        finish = this_month
        if this_month.month == 1:
            begin = this_month.replace(year=this_month.year - 1, month=12)
        else:
            begin = this_month.replace(month=this_month.month - 1)
        return begin, finish, False
    if key == "custom":
        begin = _parse_datetime(start)
        finish = _parse_datetime(end)
        if finish is not None:
            finish = _day_start(finish) + timedelta(days=1)
        return begin, finish, False
    return None, None, False


def _doc_ids_by_study_time(preset: str | None, start: str | None, end: str | None) -> set[int] | None:
    begin, finish, uncategorized = _resolve_study_range(preset, start, end)
    if uncategorized:
        return {int(d["id"]) for d in DOCS.values() if not d.get("study_time")}
    if begin is None and finish is None:
        return None
    matched: set[int] = set()
    for doc in DOCS.values():
        raw = doc.get("study_time")
        if not raw:
            continue
        stamp = _parse_datetime(str(raw))
        if stamp is None:
            continue
        if begin is not None and stamp < begin:
            continue
        if finish is not None and stamp >= finish:
            continue
        matched.add(int(doc["id"]))
    return matched


def _filter_questions(
    *,
    qtype: str | None = None,
    doc_ids: set[int] | None = None,
    categories: set[str] | None = None,
    mastered: bool | None = None,
    difficulty: int | None = None,
    is_wrong: bool = False,
    keyword: str | None = None,
) -> list[dict]:
    items = [q for q in QUESTIONS.values() if q.get("is_active", True)]
    if qtype:
        items = [q for q in items if q["type"] == qtype]
    if doc_ids is not None:
        items = [q for q in items if int(q["doc_id"]) in doc_ids]
    if categories:
        items = [q for q in items if question_topic(q) in categories]
    if mastered is not None:
        items = [q for q in items if bool(q.get("mastered")) == mastered]
    if difficulty is not None:
        items = [q for q in items if q.get("difficulty") == difficulty]
    if is_wrong:
        wrong_ids = {w["question_id"] for w in WRONG_ITEMS.values() if not w["mastered"]}
        items = [q for q in items if q["id"] in wrong_ids]
    if keyword and isinstance(keyword, str):
        low = keyword.strip().lower()
        if low:
            def question_haystack(q: dict) -> str:
                src = q.get("source_ref") or {}
                parts = [
                    q.get("stem"), q.get("question"), q.get("answer"),
                    q.get("reference_answer"), q.get("analysis"), question_topic(q),
                    src.get("doc_name"), src.get("source"), src.get("url"),
                    src.get("category"), src.get("section"),
                ]
                return " ".join(str(part or "") for part in parts).lower()
            items = [q for q in items if low in question_haystack(q)]
    return items


def _synthesize_response(text: str, *, word_id: int | None = None) -> Response:
    """用真实 TTS 生成音频并返回 MP3；失败时返回 1007 错误。"""
    from app.services.tts_service import synthesize_audio

    try:
        path = synthesize_audio(text, word_id=word_id, allow_placeholder=False)
    except Exception as exc:
        return err(1007, f"语音生成失败：{exc}")
    return FileResponse(path, media_type="audio/mpeg", filename=(str(word_id) + ".mp3") if word_id else "tts.mp3")


def score_answer(user_answer: str, ref_answer: str) -> int:
    """Local fallback scorer used only when SiliconFlow is unavailable."""
    text = user_answer.strip()
    if not text:
        return 0
    chars = set(ref_answer)
    hit = sum(1 for ch in chars if ch in text)
    ratio = hit / max(1, len(chars))
    return int(min(100, 30 + ratio * 70))


def _start_document_generate(document_id: int, *, rebuild: bool = False) -> dict | None:
    """Queue real LLM question generation; fall back to sync run if Redis is down."""
    from app.services import document_service
    from app.tasks.question_tasks import run_generate_questions

    doc = DOCS.get(document_id)
    if doc is None:
        return None
    running = sum(1 for d in DOCS.values() if d.get("generation_status") == "generating")
    if doc.get("generation_status") == "generating":
        return doc
    if running >= settings.generation_max_concurrency:
        doc["error_message"] = "生成任务已达并发上限"
        DOCS[document_id] = doc
        sync_from_db(sys.modules[__name__])
        return doc

    doc["generation_status"] = "generating"
    doc["error_message"] = None
    DOCS[document_id] = doc
    sync_from_db(sys.modules[__name__])

    if _redis_ready():
        try:
            document_service.dispatch_generation(document_id, "all", regenerate=rebuild)
            return doc
        except Exception:
            logger.warning("dispatch_generation failed for document %s, running sync", document_id, exc_info=True)

    result = run_generate_questions(document_id, "all", regenerate=rebuild)
    load_from_db(sys.modules[__name__])
    refreshed = DOCS.get(document_id) or doc
    if result.get("status") == "failed":
        refreshed["generation_status"] = "failed"
        refreshed["error_message"] = result.get("error")
        DOCS[document_id] = refreshed
        sync_from_db(sys.modules[__name__])
    return DOCS.get(document_id)


# ---------- 文档接口 ----------
@api_router.get("/documents")
def list_documents(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    parse_status: str | None = None,
    generation_status: str | None = None,
):
    # Celery 写的是 MySQL，列表前先回读，避免一直停在「待解析」
    load_from_db(sys.modules[__name__])
    items = list(DOCS.values())
    if parse_status:
        items = [d for d in items if d["parse_status"] == parse_status]
    if generation_status:
        items = [d for d in items if d["generation_status"] == generation_status]
    return ok(items[(page - 1) * page_size: page * page_size])


@api_router.post("/documents")
async def upload_document(
    file: UploadFile = File(...),
    study_time: str | None = Form(None),
):
    filename = file.filename or "upload.md"
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTS:
        return err(1005, "不支持的文件格式，允许：" + ", ".join(sorted(ALLOWED_EXTS)))
    max_bytes = settings.max_upload_mb * 1024 * 1024
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    doc_id = next_id(DOCS)
    stored = UPLOAD_DIR / ("doc_" + str(doc_id) + "_" + uuid.uuid4().hex[:8] + suffix)
    size_bytes = 0
    oversized = False
    try:
        with stored.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size_bytes += len(chunk)
                if size_bytes > max_bytes:
                    oversized = True
                    break
                out.write(chunk)
    finally:
        if oversized:
            stored.unlink(missing_ok=True)
    if oversized:
        return err(1004, "文件超过 " + str(settings.max_upload_mb) + "MB 上限")
    study_dt = _parse_datetime(study_time)
    item = {
        "id": doc_id,
        "user_id": settings.default_user_id,
        "filename": Path(filename).name,
        "format": suffix.lstrip("."),
        "size_bytes": size_bytes,
        "uploaded_at": now_iso(),
        "study_time": study_dt.isoformat(timespec="seconds") if study_dt else None,
        "parse_status": "uploaded",
        "generation_status": "idle",
        "chunk_count": 0,
        "error_message": None,
        "stored_path": str(stored),
    }
    DOCS[doc_id] = item
    sync_from_db(sys.modules[__name__])
    # 上传后立刻解析：Celery 可用则异步，否则同步执行，避免一直停在「待解析」
    item = _start_document_parse(doc_id) or item
    return JSONResponse(status_code=201, content=ok(item))


@api_router.patch("/documents/{document_id}/study-time")
def update_document_study_time(document_id: int, payload: dict):
    load_from_db(sys.modules[__name__])
    doc = DOCS.get(document_id)
    if not doc:
        return err(1002, "文档不存在")
    raw = payload.get("study_time")
    if raw in (None, ""):
        doc["study_time"] = None
    else:
        parsed = _parse_datetime(str(raw))
        if parsed is None:
            return err(1001, "study_time 格式错误，请用 YYYY-MM-DD 或 ISO 时间")
        doc["study_time"] = parsed.isoformat(timespec="seconds")
    DOCS[document_id] = doc
    sync_from_db(sys.modules[__name__])
    return ok(doc)


@api_router.patch("/documents/study-time/batch")
def batch_update_document_study_time(payload: dict):
    load_from_db(sys.modules[__name__])
    ids = payload.get("doc_ids") or payload.get("ids") or []
    if not isinstance(ids, list) or not ids:
        return err(1001, "doc_ids 不能为空")
    raw = payload.get("study_time")
    parsed = None
    if raw not in (None, ""):
        parsed = _parse_datetime(str(raw))
        if parsed is None:
            return err(1001, "study_time 格式错误，请用 YYYY-MM-DD 或 ISO 时间")
    updated = []
    for item in ids:
        try:
            doc_id = int(item)
        except (TypeError, ValueError):
            continue
        doc = DOCS.get(doc_id)
        if not doc:
            continue
        doc["study_time"] = parsed.isoformat(timespec="seconds") if parsed else None
        DOCS[doc_id] = doc
        updated.append(doc)
    sync_from_db(sys.modules[__name__])
    return ok({"updated": len(updated), "items": updated})


@api_router.get("/documents/{document_id}/status")
def document_status(document_id: int):
    load_from_db(sys.modules[__name__])
    doc = DOCS.get(document_id)
    if not doc:
        return err(1002, "文档不存在")
    state = doc["generation_status"]
    parse_status = doc["parse_status"]
    question_count = int(doc.get("question_count") or 0)
    mode = doc.get("generation_mode")
    if parse_status in ("embedded", "parsed", "chunked") and state in ("completed", "idle"):
        progress = 100
    elif parse_status == "parsing":
        progress = 25
    elif state == "generating":
        # Soft progress while LLM / extract runs; avoid looking frozen at 50%.
        if question_count > 0:
            progress = min(90, 40 + question_count * 2)
        else:
            updated = str(doc.get("updated_at") or "")
            try:
                started = datetime.fromisoformat(updated.replace("Z", "+00:00").replace("+00:00", ""))
                elapsed = max(0, (datetime.utcnow() - started.replace(tzinfo=None)).total_seconds())
            except Exception:
                elapsed = 30
            progress = min(90, 35 + int(elapsed / 6))
    elif state == "failed":
        progress = 0
    else:
        progress = 0
    hint = None
    if state == "generating":
        hint = "正在处理题目（原文抽取很快；模型出题约 1～3 分钟）"
    elif state == "failed":
        hint = doc.get("error_message") or "生成失败"
    mode_label = None
    if mode == "qa_extract":
        mode_label = "原文抽取"
    elif mode == "llm":
        mode_label = "模型出题"
    return ok({
        "id": document_id,
        "parse_status": parse_status,
        "generation_status": state,
        "generation_mode": mode,
        "generation_mode_label": mode_label,
        "progress": progress,
        "question_count": question_count,
        "error_message": doc.get("error_message"),
        "hint": hint,
    })


@api_router.post("/documents/{document_id}/generate")
def generate_document(document_id: int):
    load_from_db(sys.modules[__name__])
    doc = DOCS.get(document_id)
    if not doc:
        return err(1002, "文档不存在")
    if doc["generation_status"] == "generating":
        return err(1003, "题目生成中，请勿重复触发")
    running = sum(1 for d in DOCS.values() if d["generation_status"] == "generating")
    if running >= settings.generation_max_concurrency:
        return err(1006, "生成任务已达并发上限")
    doc = _start_document_generate(document_id, rebuild=False) or doc
    return ok({
        "id": document_id,
        "doc_id": document_id,
        "generation_status": doc.get("generation_status"),
        "status": doc.get("generation_status"),
        "task_status": doc.get("generation_status"),
    })


@api_router.post("/documents/{document_id}/pause")
def pause_document(document_id: int):
    load_from_db(sys.modules[__name__])
    doc = DOCS.get(document_id)
    if not doc:
        return err(1002, "文档不存在")
    if doc.get("generation_status") != "generating":
        return err(1003, "当前没有进行中的生成任务")
    from app.tasks.question_tasks import pause_generation

    pause_generation(document_id)
    doc["generation_status"] = "paused"
    DOCS[document_id] = doc
    sync_from_db(sys.modules[__name__])
    return ok({"id": document_id, "doc_id": document_id, "generation_status": "paused", "status": "paused", "task_status": "paused"})


@api_router.post("/documents/{document_id}/retry")
def retry_document(document_id: int, rebuild: bool = Query(False)):
    load_from_db(sys.modules[__name__])
    doc = DOCS.get(document_id)
    if not doc:
        return err(1002, "文档不存在")
    # 还没解析完时，先重新解析入库
    if doc.get("parse_status") in ("uploaded", "parsing", "failed", "pending_media"):
        doc = _start_document_parse(document_id) or doc
        return ok({
            "id": document_id,
            "doc_id": document_id,
            "generation_status": doc.get("generation_status") or "idle",
            "parse_status": doc.get("parse_status"),
            "status": doc.get("parse_status"),
            "task_status": doc.get("parse_status"),
            "rebuilt": rebuild,
        })
    if doc.get("generation_status") == "generating":
        return err(1003, "题目生成中，请勿重复触发")
    # idle 首次生成；已有题目时默认重建
    should_rebuild = rebuild or doc.get("generation_status") in ("completed", "failed", "paused")
    doc = _start_document_generate(document_id, rebuild=should_rebuild) or doc
    return ok({
        "id": document_id,
        "doc_id": document_id,
        "generation_status": doc.get("generation_status"),
        "status": doc.get("generation_status"),
        "task_status": doc.get("generation_status"),
        "rebuilt": should_rebuild,
    })


@api_router.delete("/documents/{document_id}")
def delete_document(document_id: int):
    load_from_db(sys.modules[__name__])
    if document_id not in DOCS:
        return err(1002, "文档不存在")
    doc = DOCS.get(document_id) or {}
    stored_path = doc.get("stored_path") or ""
    user_id = int(doc.get("user_id") or 1)
    # 清理向量库与磁盘文件；外部清理失败只记日志，不阻断数据库删除主流程。
    try:
        from app.services import milvus_service
        milvus_service.delete_document(document_id, user_id=user_id)
    except Exception as exc:
        print(f"[delete_document] milvus cleanup failed for doc {document_id}: {exc}", flush=True)
    if stored_path:
        try:
            path = Path(stored_path)
            if path.is_file():
                path.unlink()
            elif path.is_dir():
                shutil.rmtree(path)
        except Exception as exc:
            print(f"[delete_document] file cleanup failed for doc {document_id}: {exc}", flush=True)
    delete_document_cascade(document_id)
    DOCS.pop(document_id, None)
    qids = {q["id"] for q in QUESTIONS.values() if q["doc_id"] == document_id}
    for qid in list(qids):
        QUESTIONS.pop(qid, None)
    for wid in [w["id"] for w in WRONG_ITEMS.values() if w["question_id"] in qids]:
        WRONG_ITEMS.pop(wid, None)
    for aid in [a["id"] for a in ANSWERS.values() if a.get("question_id") in qids]:
        ANSWERS.pop(aid, None)
    for tid in [t["id"] for t in TERMS.values() if int(t.get("doc_id") or 0) == int(document_id)]:
        TERMS.pop(tid, None)
    for wid in [w["id"] for w in WORDS.values() if int(w.get("doc_id") or 0) == int(document_id)]:
        WORDS.pop(wid, None)
    sync_from_db(sys.modules[__name__])
    return ok({"id": document_id, "deleted": True})


@api_router.get("/documents/{document_id}/file")
def document_file(document_id: int):
    load_from_db(sys.modules[__name__])
    doc = DOCS.get(document_id)
    if not doc:
        return err(1002, "文档不存在")
    path = Path(doc["stored_path"])
    if not path.exists():
        return err(1002, "文件已丢失")
    return FileResponse(path, filename=doc["filename"])


# ---------- 题目接口 ----------
@api_router.get("/knowledge-categories")
def get_knowledge_categories():
    # Kept for API compatibility; knowledge categories are no longer used.
    return ok({"items": [], "used": []})


@api_router.get("/questions")
def list_questions(
    type: str | None = Query(None),
    doc_ids: str | None = None,
    doc_id: str | None = None,
    categories: str | None = None,
    category: str | None = None,
    mastered: bool | None = None,
    study_preset: str | None = None,
    study_start: str | None = None,
    study_end: str | None = None,
    difficulty: int | None = None,
    is_wrong: bool = Query(False),
    keyword: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=5000),
    limit: int | None = None,
):
    load_from_db(sys.modules[__name__])
    qtype = None
    if type not in (None, "", "all"):
        qtype = "fill_blank" if type == "fill" else type
        if qtype not in QUESTION_TYPES:
            return err(1001, "type 必须是 qa/fill_blank/choice/all")
    raw = doc_ids or doc_id
    id_set: set[int] | None = None
    if raw:
        try:
            id_set = {int(part) for part in raw.split(",") if part.strip()}
        except ValueError:
            return err(1001, "doc_ids 格式错误")
    study_ids = _doc_ids_by_study_time(study_preset, study_start, study_end)
    if study_ids is not None:
        id_set = study_ids if id_set is None else (id_set & study_ids)
    category_set: set[str] | None = None
    raw_cats = categories or category
    if raw_cats:
        category_set = {part.strip() for part in raw_cats.split(",") if part.strip()}
    items = _filter_questions(
        qtype=qtype,
        doc_ids=id_set,
        categories=category_set,
        mastered=mastered,
        difficulty=difficulty,
        is_wrong=is_wrong,
        keyword=keyword,
    )
    size = limit or page_size
    sliced = items[:size] if limit else items[(page - 1) * size: page * size]
    enriched = [{**q, "topic": question_topic(q)} for q in sliced]
    return ok({"items": enriched, "total": len(items)})


@api_router.get("/questions/topics")
def list_question_topics(
    doc_ids: str | None = None,
    doc_id: str | None = None,
    type: str | None = Query(None),
    mastered: bool | None = None,
):
    """题目复习左侧主题目录：按出处主题聚合题量。"""
    load_from_db(sys.modules[__name__])
    qtype = None
    if type not in (None, "", "all"):
        qtype = "fill_blank" if type == "fill" else type
        if qtype not in QUESTION_TYPES:
            return err(1001, "type 必须是 qa/fill_blank/choice/all")
    raw = doc_ids or doc_id
    id_set: set[int] | None = None
    if raw:
        try:
            id_set = {int(part) for part in raw.split(",") if part.strip()}
        except ValueError:
            return err(1001, "doc_ids 格式错误")
    items = _filter_questions(qtype=qtype, doc_ids=id_set, mastered=mastered)
    counts: dict[str, int] = {}
    for q in items:
        topic = question_topic(q)
        counts[topic] = counts.get(topic, 0) + 1
    topics = [
        {"name": name, "count": count, "kind": topic_kind(name)}
        for name, count in sorted(counts.items(), key=lambda x: topic_sort_key(x[0]))
    ]
    return ok({"items": topics, "total": len(items)})


@api_router.post("/questions/topics/backfill")
def backfill_topics(only_empty: bool = True):
    """识别并回填题目主题到 knowledge_category（宝典目录 / 章节 / 关键词）。"""
    return ok(backfill_question_topics(only_empty=only_empty))


@api_router.post("/questions")
def create_question(payload: dict):
    load_from_db(sys.modules[__name__])
    stem = str(payload.get("stem") or payload.get("question") or "").strip()
    if not stem:
        return err(1001, "题干不能为空")
    answer = str(payload.get("answer") or payload.get("reference_answer") or "").strip()
    if not answer:
        return err(1001, "答案不能为空")
    try:
        doc_id = int(payload.get("doc_id", 1))
    except (TypeError, ValueError):
        return err(1001, "doc_id 必须是数字")
    qtype = str(payload.get("type") or payload.get("question_type") or "qa")
    if qtype == "fill":
        qtype = "fill_blank"
    if qtype not in QUESTION_TYPES:
        return err(1001, "type 必须是 qa/fill_blank/choice")
    qid = next_id(QUESTIONS)
    question = make_question(
        qid, doc_id, qtype,
        stem,
        answer,
        page=int(payload.get("source_page") or 1),
        options=payload.get("options"),
        analysis=payload.get("analysis"),
    )
    QUESTIONS[qid] = question
    sync_from_db(sys.modules[__name__])
    return ok(question)


@api_router.get("/questions/{question_id}")
def get_question(question_id: int):
    load_from_db(sys.modules[__name__])
    question = QUESTIONS.get(question_id)
    if not question:
        return err(1002, "题目不存在")
    return ok(question)


@api_router.put("/questions/{question_id}")
def update_question(question_id: int, payload: dict):
    load_from_db(sys.modules[__name__])
    question = QUESTIONS.get(question_id)
    if not question:
        return err(1002, "题目不存在")
    allowed = {
        "stem", "options", "answer", "analysis", "source_ref", "difficulty",
        "is_active", "knowledge_category", "mastered",
    }
    for key, value in payload.items():
        if key in allowed:
            question[key] = value
    if "stem" in payload:
        question["question"] = payload["stem"]
    if "answer" in payload:
        question["reference_answer"] = payload["answer"]
    # Only touch the topic/category when the caller actually supplied it.
    # Clearing it on every update silently dropped manual categories and
    # broke keyword/topic filtering whenever the front-end edited a question.
    if "knowledge_category" in payload:
        category = payload.get("knowledge_category") or None
        question["knowledge_category"] = category
        source_ref = dict(question.get("source_ref") or {})
        if category:
            source_ref["category"] = category
        else:
            source_ref.pop("category", None)
        question["source_ref"] = source_ref
    # Question.mastered is the source of truth; mirror onto wrong-book rows.
    if "mastered" in payload:
        mastered = bool(payload.get("mastered"))
        question["mastered"] = mastered
        for wrong in WRONG_ITEMS.values():
            if int(wrong.get("question_id") or 0) == int(question_id):
                wrong["mastered"] = mastered
                if mastered:
                    wrong["stage"] = "mastered"
                elif wrong.get("stage") == "mastered":
                    wrong["stage"] = "stage_1"
    sync_from_db(sys.modules[__name__])
    return ok(question)


@api_router.delete("/questions/{question_id}")
def delete_question(question_id: int):
    load_from_db(sys.modules[__name__])
    if question_id not in QUESTIONS:
        return err(1002, "题目不存在")
    delete_question_cascade(question_id)
    QUESTIONS.pop(question_id, None)
    for wid in [w["id"] for w in WRONG_ITEMS.values() if int(w.get("question_id") or 0) == int(question_id)]:
        WRONG_ITEMS.pop(wid, None)
    for aid in [a["id"] for a in ANSWERS.values() if int(a.get("question_id") or 0) == int(question_id)]:
        ANSWERS.pop(aid, None)
    sync_from_db(sys.modules[__name__])
    return ok({"id": question_id, "deleted": True})


@api_router.post("/questions/{question_id}/answer")
def answer_question(question_id: int, payload: dict):
    load_from_db(sys.modules[__name__])
    question = QUESTIONS.get(question_id)
    if not question:
        return err(1002, "题目不存在")
    user_answer = str(payload.get("user_answer", "") or "")
    voice_input = bool(payload.get("voice_input", False))
    if not user_answer.strip():
        return err(1001, "user_answer 不能为空")

    src = dict(question.get("source_ref") or {})
    try:
        from app.services import llm_service

        graded = llm_service.grade_answer(question=question, user_answer=user_answer, source_ref=src)
    except Exception:
        score = score_answer(user_answer, str(question.get("answer") or ""))
        graded = {
            "score": score,
            "is_correct": score >= settings.wrong_answer_threshold,
            "analysis": question.get("analysis") or "模型评分暂不可用，已使用本地兜底评分。",
            "feedback": {
                "correct_points": [],
                "missing_points": [],
                "inaccurate_points": [],
                "suggestions": ["模型暂不可用，请对照参考答案自查。"],
            },
            "source_ref": src,
        }

    score = int(graded.get("score") or 0)
    is_correct = bool(graded.get("is_correct", score >= settings.wrong_answer_threshold))
    detail = graded.get("feedback") if isinstance(graded.get("feedback"), dict) else {}
    suggestions = detail.get("suggestions") or []
    if isinstance(suggestions, str):
        suggestions = [suggestions]
    locator_parts: list[str] = []
    if src.get("qa_no") is not None:
        locator_parts.append("第 " + str(src.get("qa_no")) + " 题")
    if src.get("section"):
        locator_parts.append(str(src.get("section")))
    if src.get("page") is not None:
        locator_parts.append("第 " + str(src.get("page")) + " 页")
    if src.get("paragraph") is not None and src.get("origin") != "qa_extract":
        locator_parts.append("第 " + str(src.get("paragraph")) + " 段")
    feedback: dict[str, Any] = {
        "correct_points": detail.get("correct_points") or [],
        "missing_points": detail.get("missing_points") or [],
        "inaccurate_points": detail.get("inaccurate_points") or [],
        "suggestions": suggestions,
        "analysis": graded.get("analysis") or question.get("analysis") or "",
        "source_name": src.get("doc_name", "示例文档"),
        "source_locator": " / ".join(locator_parts) if locator_parts else "",
        "source_excerpt": question.get("answer") or "",
    }
    answer_id = next_id(ANSWERS)
    ANSWERS[answer_id] = {
        "id": answer_id,
        "user_id": settings.default_user_id,
        "question_id": question_id,
        "doc_id": question["doc_id"],
        "type": question["type"],
        "user_answer": user_answer,
        "voice_input": voice_input,
        "score": score,
        "is_correct": is_correct,
        "feedback": feedback,
        "answered_at": now_iso(),
    }
    wrong_item_id = None
    if not is_correct:
        existing = next((w for w in WRONG_ITEMS.values() if w["question_id"] == question_id), None)
        if existing:
            existing["wrong_count"] += 1
            existing["last_wrong_at"] = now_iso()
            wrong_item_id = existing["id"]
        else:
            wrong_item_id = next_id(WRONG_ITEMS)
            WRONG_ITEMS[wrong_item_id] = {
                "id": wrong_item_id,
                "user_id": settings.default_user_id,
                "question_id": question_id,
                "wrong_count": 1,
                "stage": "stage_1",
                "next_review_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
                "mastered": False,
                "last_wrong_at": now_iso(),
            }
    sync_from_db(sys.modules[__name__])
    plan_progress = None
    try:
        from app.services import review_plan_service as plan_svc

        updated_plan = plan_svc.mark_done_by_answer(
            question_id=int(question_id),
            wrong_item_id=int(wrong_item_id) if wrong_item_id is not None else None,
            user_id=settings.default_user_id,
        )
        if updated_plan:
            plan_progress = {
                "plan_id": updated_plan.get("id"),
                "title": updated_plan.get("title"),
                "done": (updated_plan.get("progress") or {}).get("done"),
                "total": (updated_plan.get("progress") or {}).get("total"),
                "completion_rate": (updated_plan.get("progress") or {}).get("completion_rate"),
            }
    except Exception:
        plan_progress = None
    # Keep locator metadata complete for「跳回原文」(stem/qa_no), not just page labels.
    out_ref = {
        **src,
        "excerpt": src.get("excerpt") or question.get("stem"),
        "qa_no": src.get("qa_no"),
        "section": src.get("section"),
        "origin": src.get("origin"),
    }
    return ok({
        "answer_id": answer_id,
        "score": score,
        "is_correct": is_correct,
        "feedback": feedback,
        "source_ref": out_ref,
        "wrong_item_id": wrong_item_id,
        "plan_progress": plan_progress,
        "analysis": feedback["analysis"],
        "suggestions": suggestions,
        "source_name": feedback["source_name"],
        "source_locator": feedback["source_locator"],
        "source_excerpt": feedback["source_excerpt"],
    })


# ---------- 术语与单词 ----------
@api_router.get("/terms")
def list_terms(keyword: str | None = None, page: int = Query(1, ge=1),
               page_size: int = Query(200, ge=1, le=500)):
    load_from_db(sys.modules[__name__])
    items = list(TERMS.values())
    if keyword:
        low = keyword.lower()
        items = [t for t in items if low in (t["name"] + t["definition"]).lower()]
    return ok(items[(page - 1) * page_size: page * page_size])


@api_router.get("/terms/{term_id}")
def get_term(term_id: int):
    load_from_db(sys.modules[__name__])
    term = TERMS.get(term_id)
    if not term:
        return err(1002, "术语不存在")
    return ok(term)


@api_router.get("/words")
def list_words(keyword: str | None = None, page: int = Query(1, ge=1),
               page_size: int = Query(200, ge=1, le=500)):
    load_from_db(sys.modules[__name__])
    items = list(WORDS.values())
    if keyword:
        low = keyword.lower()
        items = [w for w in items if low in (w["word"] + (w.get("meaning") or "")).lower()]
    return ok(items[(page - 1) * page_size: page * page_size])


@api_router.get("/words/{word_id}")
def get_word(word_id: int):
    load_from_db(sys.modules[__name__])
    word = WORDS.get(word_id)
    if not word:
        return err(1002, "单词不存在")
    return ok(word)


@api_router.get("/words/{word_id}/audio")
def word_audio(word_id: int):
    load_from_db(sys.modules[__name__])
    word = WORDS.get(word_id)
    if not word:
        return err(1002, "单词不存在")
    return _synthesize_response(word["word"], word_id=word_id)


# ---------- 错题本 ----------
def _wrong_with_question(item: dict) -> dict:
    data = dict(item)
    question = QUESTIONS.get(item["question_id"])
    data["question"] = question
    if question is not None:
        # Prefer question.mastered as source of truth when present.
        data["mastered"] = bool(question.get("mastered")) or bool(item.get("mastered"))
    return data


@api_router.post("/wrong")
def add_wrong_book_item(payload: dict):
    """手动将一道题加入错题本；已存在则计数 +1 并返回现有条目。"""
    load_from_db(sys.modules[__name__])
    question_id = payload.get("question_id")
    if question_id is None:
        return err(1001, "question_id 不能为空")
    try:
        question_id = int(question_id)
    except (TypeError, ValueError):
        return err(1001, "question_id 格式错误")
    question = QUESTIONS.get(question_id)
    if question is None:
        return err(1002, "题目不存在")
    existing = next((w for w in WRONG_ITEMS.values() if w["question_id"] == question_id), None)
    now = now_iso()
    if existing:
        # 已在错题本里：累加错误次数、刷新时间、重置排期（方便马上复习）
        existing["wrong_count"] = int(existing.get("wrong_count") or 0) + 1
        existing["last_wrong_at"] = now
        existing["mastered"] = False
        existing["stage"] = "stage_1"
        # A wrong answer must reset the mastered flag on the question itself,
        # otherwise the question stays hidden from the wrong-book view.
        question = QUESTIONS.get(int(existing.get("question_id") or 0))
        if question:
            question["mastered"] = False
        existing["next_review_at"] = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        sync_from_db(sys.modules[__name__])
        return ok(_wrong_with_question(existing))
    item_id = next_id(WRONG_ITEMS)
    new_item = {
        "id": item_id,
        "user_id": settings.default_user_id,
        "question_id": question_id,
        "wrong_count": 1,
        "stage": "stage_1",
        "next_review_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "mastered": False,
        "last_wrong_at": now,
    }
    WRONG_ITEMS[item_id] = new_item
    sync_from_db(sys.modules[__name__])
    return ok(_wrong_with_question(new_item))


@api_router.get("/wrong")
def list_wrong(mastered: bool | None = None, due_only: bool = Query(False),
               page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    load_from_db(sys.modules[__name__])
    items = [_wrong_with_question(w) for w in WRONG_ITEMS.values()]
    # Drop orphans (question already gone).
    items = [w for w in items if w.get("question")]
    if mastered is not None:
        items = [w for w in items if bool(w.get("mastered")) == mastered]
    if due_only:
        now = datetime.now(timezone.utc)
        filtered = []
        for w in items:
            try:
                due = datetime.fromisoformat(str(w["next_review_at"]).replace("Z", "+00:00"))
                if due.tzinfo is None:
                    due = due.replace(tzinfo=timezone.utc)
                if due <= now:
                    filtered.append(w)
            except Exception:
                filtered.append(w)
        items = filtered
    return ok(items[(page - 1) * page_size: page * page_size])


@api_router.get("/wrong/{item_id}")
def get_wrong_item(item_id: int):
    load_from_db(sys.modules[__name__])
    item = WRONG_ITEMS.get(item_id)
    if not item:
        return err(1002, "错题不存在")
    return ok(_wrong_with_question(item))


@api_router.post("/wrong/{item_id}/master")
def master_wrong(item_id: int):
    load_from_db(sys.modules[__name__])
    item = WRONG_ITEMS.get(item_id)
    if not item:
        return err(1002, "错题不存在")
    item["mastered"] = True
    item["stage"] = "mastered"
    question = QUESTIONS.get(item["question_id"])
    if question is not None:
        question["mastered"] = True
    sync_from_db(sys.modules[__name__])
    return ok({"id": item_id, "mastered": True, "stage": "mastered"})


@api_router.delete("/wrong/{item_id}")
def delete_wrong(item_id: int):
    load_from_db(sys.modules[__name__])
    if item_id not in WRONG_ITEMS:
        return err(1002, "错题不存在")
    delete_wrong_item(item_id)
    WRONG_ITEMS.pop(item_id, None)
    sync_from_db(sys.modules[__name__])
    return ok({"id": item_id, "deleted": True})


# ---------- 统计 ----------
@api_router.get("/stats/accuracy")
def stats_accuracy(group_by: str = Query("doc"), doc_id: int | None = None,
                   start_date: str | None = None, end_date: str | None = None):
    load_from_db(sys.modules[__name__])
    if group_by not in GROUP_BY:
        return err(1001, "group_by 必须是 doc/type/category/term")
    records = list(ANSWERS.values())
    if doc_id is not None:
        records = [a for a in records if a.get("doc_id") == doc_id]
    if start_date:
        records = [a for a in records if a["answered_at"][:10] >= start_date]
    if end_date:
        records = [a for a in records if a["answered_at"][:10] <= end_date]
    grouped: dict[str, dict] = {}
    for record in records:
        question = QUESTIONS.get(record.get("question_id"), {})
        if group_by == "doc":
            doc = DOCS.get(record.get("doc_id"), {})
            key = doc.get("filename") or str(record.get("doc_id") or "未知文档")
        elif group_by == "type":
            key = type_label(record.get("type"))
        else:
            key = question_category(question)
        entry = grouped.setdefault(key, {"key": key, "total": 0, "correct": 0})
        entry["total"] += 1
        if record["is_correct"]:
            entry["correct"] += 1
    groups = []
    for entry in grouped.values():
        entry["accuracy"] = round(entry["correct"] / entry["total"], 4) if entry["total"] else 0.0
        groups.append(entry)
    groups.sort(key=lambda g: -g["total"])
    return ok({"groups": groups, "total_answers": len(records)})


@api_router.get("/stats/weak-points")
def stats_weak_points(top_n: int = Query(10, ge=1, le=100)):
    load_from_db(sys.modules[__name__])
    # 只根据已提交的练习记录统计，不使用错题本里手工构造的数字
    aggregated: dict[str, dict] = {}
    for record in ANSWERS.values():
        question = QUESTIONS.get(record.get("question_id"), {})
        key = question_category(question)
        entry = aggregated.setdefault(key, {
            "key": key, "name": key, "term_name": None,
            "total": 0, "wrong_count": 0,
        })
        entry["total"] += 1
        if not record.get("is_correct"):
            entry["wrong_count"] += 1
    points = [p for p in aggregated.values() if p["wrong_count"] > 0]
    points.sort(key=lambda p: (-p["wrong_count"], -p["total"]))
    points = points[:top_n]
    for p in points:
        p["accuracy"] = round((p["total"] - p["wrong_count"]) / p["total"], 4) if p["total"] else 0.0
    return ok({"items": points, "points": points})


@api_router.get("/stats/overview")
def stats_overview():
    load_from_db(sys.modules[__name__])
    total = len(ANSWERS)
    scores = [a["score"] for a in ANSWERS.values() if a.get("score") is not None]
    average = round(sum(scores) / len(scores), 2) if scores else 0
    correct = sum(1 for a in ANSWERS.values() if a["is_correct"])
    accuracy = round(correct / total * 100, 1) if total else 0
    return ok({
        "total_answers": total,
        "average_score": average,
        "accuracy": accuracy,
    })


# ---------- 原文检索 ----------
@api_router.get("/source/{document_id}")
def source_context(
    document_id: int,
    page: int | None = None,
    paragraph: int | None = None,
    chunk_index: int | None = None,
    context_radius: int = Query(1, ge=0, le=5),
    stem: str | None = None,
    qa_no: str | None = None,
    excerpt: str | None = None,
    q: str | None = None,
):
    """Return original passage. Prefer stem/qa_no/excerpt locate over stale chunk_id."""
    load_from_db(sys.modules[__name__])
    doc = DOCS.get(document_id)
    if not doc:
        return err(1002, "文档不存在")

    full_text = ""
    try:
        from app.services import parse_service

        path = doc.get("stored_path") or ""
        blocks = parse_service.extract_page_text(path, doc.get("filename"))
        full_text = "\n\n".join(str(text or "") for _, text in blocks).strip()
    except Exception:
        full_text = ""

    locate_stem = (stem or q or "").strip() or None
    locate_excerpt = (excerpt or "").strip() or None
    locate_qa = (qa_no or "").strip() or None
    want_text_locate = bool(locate_stem or locate_qa or locate_excerpt)

    if full_text and want_text_locate:
        from app.services import source_locate_service

        located = source_locate_service.locate_passage(
            full_text,
            stem=locate_stem,
            qa_no=locate_qa,
            excerpt=locate_excerpt,
            context_radius=context_radius,
        )
        if located and located.get("chunks"):
            chunks = []
            for item in located["chunks"]:
                chunks.append({
                    "chunk_index": item.get("chunk_index"),
                    "page": item.get("page"),
                    "paragraph": item.get("paragraph"),
                    "qa_no": item.get("qa_no"),
                    "stem": item.get("stem"),
                    "section": item.get("section"),
                    "highlight": bool(item.get("highlight")),
                    "content": item.get("content"),
                    "doc_name": doc.get("filename"),
                })
            return ok({
                "doc_id": document_id,
                "doc_name": doc.get("filename"),
                "mode": located.get("mode"),
                "section": located.get("section"),
                "qa_no": located.get("qa_no"),
                "stem": located.get("stem"),
                "page": None,
                "paragraph": None,
                "chunk_index": next((c["chunk_index"] for c in chunks if c.get("highlight")), chunks[0]["chunk_index"]),
                "chunks": chunks,
                "content": located.get("content") or "\n\n".join(c["content"] for c in chunks),
            })
        # Text locate requested but failed: do NOT fall through to bogus chunk_id windows.
        return err(1002, "未在原文中定位到该题目，请检查题干或题号")

    # Fallback: chunk windows (only when no textual locator was requested).
    text_by_index: dict[int, tuple[int | None, str]] = {}
    try:
        from app.services import chunk_service, parse_service

        path = doc.get("stored_path") or ""
        blocks = parse_service.extract_page_text(path, doc.get("filename"))
        drafts: list[dict[str, Any]] = []
        for page_no, text in blocks:
            drafts.extend(
                chunk_service.chunk_document_text(
                    text,
                    source=doc.get("filename") or "",
                    page=page_no,
                )
            )
        for draft in drafts:
            idx = int(draft.get("chunk_index") or 0)
            content = str(draft.get("content") or "").strip()
            if content:
                text_by_index[idx] = (draft.get("page"), content)
    except Exception:
        text_by_index = {}

    if not text_by_index and full_text:
        # Last resort: return a window of the raw file around excerpt/stem if any.
        snippet = full_text[:1200]
        return ok({
            "doc_id": document_id,
            "doc_name": doc.get("filename"),
            "mode": "raw",
            "page": page,
            "paragraph": paragraph,
            "chunk_index": 0,
            "chunks": [{
                "chunk_index": 0,
                "page": page,
                "paragraph": paragraph,
                "highlight": True,
                "content": snippet,
                "doc_name": doc.get("filename"),
            }],
            "content": snippet,
        })

    if not text_by_index:
        return err(1002, "文档原文不可用")

    indexes = sorted(text_by_index.keys())
    # Ignore absurd chunk_index (often DB chunk row id mistaken as index).
    center_idx = indexes[0]
    if chunk_index is not None and int(chunk_index) in text_by_index:
        center_idx = int(chunk_index)
    elif page is not None:
        center_idx = next((i for i in indexes if text_by_index[i][0] == page), indexes[0])

    pos = indexes.index(center_idx)
    start = max(0, pos - int(context_radius))
    end = min(len(indexes), pos + int(context_radius) + 1)
    selected = indexes[start:end]
    chunks = []
    for i in selected:
        page_no, content = text_by_index[i]
        chunks.append({
            "chunk_index": i,
            "page": page_no,
            "paragraph": paragraph,
            "highlight": i == center_idx,
            "content": content,
            "doc_name": doc.get("filename"),
        })
    return ok({
        "doc_id": document_id,
        "doc_name": doc.get("filename"),
        "mode": "chunk",
        "page": page or (chunks[0].get("page") if chunks else None),
        "paragraph": paragraph,
        "chunk_index": center_idx,
        "chunks": chunks,
        "content": "\n\n".join(c["content"] for c in chunks),
    })


# ---------- TTS ----------
@api_router.post("/tts")
def tts(payload: dict):
    word_id = payload.get("word_id")
    text = payload.get("text")
    voice = payload.get("voice") or "default"
    speed = payload.get("speed", 1.0)
    if not word_id and not text:
        return err(1001, "word_id 或 text 至少提供一个")
    if word_id:
        wid = int(word_id)
        word = WORDS.get(wid)
        if not word:
            return err(1002, "单词不存在")
        audio_url = "/api/words/" + str(wid) + "/audio"
    else:
        audio_url = "/api/tts?word=" + str(text)
    return ok({"audio_url": audio_url, "voice": voice, "speed": speed})


@api_router.get("/tts")
def tts_stream(word: str = Query(...)):
    return _synthesize_response(word)


# ---------- 健康 ----------
@api_router.get("/health")
def health():
    data = {
        "status": "ok",
        "app": settings.app_name,
        "env": settings.app_env,
        "version": "1.0.0",
        "seeded_questions": len(QUESTIONS),
    }
    return ok(data)


@api_router.get("/answers/{answer_id}/feedback")
def get_answer_feedback(answer_id: int):
    """兼容端点：前端 getAnswerFeedback；主契约中反馈在 POST answer 响应内。"""
    load_from_db(sys.modules[__name__])
    record = ANSWERS.get(answer_id)
    if not record:
        return err(1002, "答题记录不存在")
    return ok(record["feedback"])


@api_router.post("/practice/session")
def create_practice_session(payload: dict):
    """按时间 / 知识点 / 文档 / 题型 / 题量组合抽题。"""
    import random

    load_from_db(sys.modules[__name__])
    types_raw = payload.get("types") or payload.get("type") or "all"
    if isinstance(types_raw, str):
        type_list = [part.strip() for part in types_raw.split(",") if part.strip()]
    else:
        type_list = [str(part).strip() for part in types_raw if str(part).strip()]
    type_list = ["fill_blank" if item == "fill" else item for item in type_list]
    if not type_list or "all" in type_list:
        allowed_types = set(QUESTION_TYPES)
    else:
        allowed_types = {item for item in type_list if item in QUESTION_TYPES}
        if not allowed_types:
            return err(1001, "types 必须是 qa/fill_blank/choice")

    doc_ids_raw = payload.get("doc_ids") or payload.get("doc_id")
    id_set: set[int] | None = None
    if doc_ids_raw not in (None, ""):
        if isinstance(doc_ids_raw, list):
            try:
                id_set = {int(item) for item in doc_ids_raw}
            except (TypeError, ValueError):
                return err(1001, "doc_ids 格式错误")
        else:
            try:
                id_set = {int(part) for part in str(doc_ids_raw).split(",") if part.strip()}
            except ValueError:
                return err(1001, "doc_ids 格式错误")

    study_ids = _doc_ids_by_study_time(
        payload.get("study_preset") or payload.get("time_preset"),
        payload.get("study_start") or payload.get("start"),
        payload.get("study_end") or payload.get("end"),
    )
    if study_ids is not None:
        id_set = study_ids if id_set is None else (id_set & study_ids)

    categories_raw = payload.get("categories") or payload.get("category")
    category_set: set[str] | None = None
    if categories_raw not in (None, ""):
        if isinstance(categories_raw, list):
            category_set = {str(item).strip() for item in categories_raw if str(item).strip()}
        else:
            category_set = {part.strip() for part in str(categories_raw).split(",") if part.strip()}

    mastered = payload.get("mastered")
    if mastered is not None and not isinstance(mastered, bool):
        mastered = str(mastered).lower() in ("1", "true", "yes")

    is_wrong_raw = payload.get("is_wrong")
    if isinstance(is_wrong_raw, bool):
        is_wrong = is_wrong_raw
    else:
        is_wrong = str(is_wrong_raw or "").lower() in ("1", "true", "yes")

    try:
        limit = int(payload.get("limit") or payload.get("count") or 10)
    except (TypeError, ValueError):
        return err(1001, "limit 必须是数字")
    limit = max(1, min(limit, 100))
    preview_only = bool(payload.get("preview_only") or payload.get("preview"))

    items = _filter_questions(
        qtype=None,
        doc_ids=id_set,
        categories=category_set,
        mastered=mastered,
        is_wrong=is_wrong,
    )
    items = [q for q in items if q["type"] in allowed_types]
    total = len(items)
    if preview_only:
        return ok({"total": total, "limit": limit, "items": []})
    random.shuffle(items)
    selected = items[:limit]
    return ok({"total": total, "limit": limit, "count": len(selected), "items": selected})


# ---------- 前端旧路径兼容别名（新契约路径为上方实现） ----------
@api_router.get("/practice/questions")
def legacy_questions(
    doc_id: str | None = Query(None),
    type: str = Query("qa"),
    limit: int = Query(10, ge=1, le=100),
    study_preset: str | None = None,
    study_start: str | None = None,
    study_end: str | None = None,
    categories: str | None = None,
):
    return list_questions(
        type=type,
        doc_id=doc_id,
        limit=limit,
        page=1,
        page_size=limit,
        is_wrong=False,
        study_preset=study_preset,
        study_start=study_start,
        study_end=study_end,
        categories=categories,
    )


@api_router.post("/practice/answers")
def legacy_answer(payload: dict):
    try:
        qid = int(payload.get("question_id", 0))
    except (TypeError, ValueError):
        return err(1001, "question_id 必须是整数")
    if qid <= 0:
        return err(1001, "question_id 必须大于 0")
    wrapped = {
        "user_answer": payload.get("answer", ""),
        "voice_input": str(payload.get("mode", "")).lower() == "voice",
    }
    return answer_question(qid, wrapped)


@api_router.get("/wrong-items")
def legacy_wrong_items():
    return list_wrong(page=1, page_size=20, due_only=False)


@api_router.post("/wrong-items/{item_id}/master")
def legacy_master_wrong(item_id: int):
    return master_wrong(item_id)


@api_router.delete("/wrong-items/{item_id}")
def legacy_delete_wrong(item_id: int):
    return delete_wrong(item_id)


@api_router.get("/retrieval/context")
def legacy_retrieval(doc_id: str = Query(...), page: int = Query(1), locator: str = Query("")):
    return source_context(int(doc_id), page=page, context_radius=1)


@api_router.post("/retrieval/search")
def retrieval_search(payload: dict):
    """混合检索调试接口：稠密 + BM25 → RRF → rerank，返回命中、引用与链路 trace。"""
    body = payload or {}
    query = str(body.get("query") or "").strip()
    if not query:
        return err(1001, "query 不能为空")
    try:
        raw_doc_id = body.get("doc_id")
        doc_id = int(raw_doc_id) if raw_doc_id not in (None, "") else None
        top_k = int(body.get("top_k") or settings.retrieval_final_k)
    except (TypeError, ValueError):
        return err(1001)
    try:
        from app.services import hybrid_retrieval_service

        result = hybrid_retrieval_service.hybrid_search(query, doc_id=doc_id, top_k=top_k)
    except Exception as exc:
        return err(1008, f"检索失败：{exc}")
    if not result.get("ok"):
        return err(1001, result.get("message") or "检索失败")
    return ok(result)


@api_router.post("/admin/refresh-from-db")
def refresh_from_db():
    """从 MySQL 重新载入内存题库，改库后无需重启进程。"""
    if os.environ.get("STUDY_REVIEW_TEST_MODE") == "1":
        return ok({"questions": len(QUESTIONS), "refreshed": False})
    try:
        total = load_from_db(sys.modules[__name__])
    except Exception as exc:
        return err(1008, f"从数据库刷新失败: {exc}")
    try:
        from app.services.hybrid_retrieval_service import invalidate_caches

        invalidate_caches()
    except Exception as exc:
        logger.warning("refresh-from-db cache invalidation failed: %s", exc, exc_info=True)
    return ok({"questions": total, "refreshed": True})


def _seed() -> None:
    if DOCS:
        return
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    seed_file = UPLOAD_DIR / "agent-intro.md"
    if not seed_file.exists():
        seed_file.write_text("# Agent 入门示例文档\n\nReAct 将推理与行动结合。\n", encoding="utf-8")
    DOCS[1] = {
        "id": 1,
        "user_id": settings.default_user_id,
        "filename": "agent-intro.md",
        "format": "md",
        "size_bytes": 20480,
        "uploaded_at": now_iso(),
        "parse_status": "embedded",
        "generation_status": "completed",
        "chunk_count": 3,
        "error_message": None,
        "stored_path": str(seed_file),
    }
    for i, (qtype, stem, answer) in enumerate(SEED_QUESTIONS):
        QUESTIONS[i + 1] = make_question(i + 1, 1, qtype, stem, answer, page=i + 1)
    TERMS[1] = {
        "id": 1,
        "user_id": settings.default_user_id,
        "doc_id": 1,
        "name": "ReAct",
        "definition": "一种将推理与行动交替进行的 Agent 框架",
        "source_ref": {"doc_name": "agent-intro.md", "page": 3},
        "created_at": now_iso(),
        "explanation": "一种将推理与行动交替进行的 Agent 框架",
        "source_name": "agent-intro.md",
        "source_locator": "第 3 页",
    }
    WORDS[1] = {
        "id": 1,
        "user_id": settings.default_user_id,
        "doc_id": 1,
        "word": "reasoning",
        "phonetic": "/ˈriːzənɪŋ/",
        "meaning": "推理；推断",
        "explanation": "指根据已知信息进行逻辑推导的过程，是 Agent 规划与决策的核心能力之一。",
        "audio_url": "/api/words/1/audio",
        "created_at": now_iso(),
    }
    WRONG_ITEMS[1] = {
        "id": 1,
        "user_id": settings.default_user_id,
        "question_id": 1,
        "wrong_count": 2,
        "stage": "stage_1",
        "next_review_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
        "mastered": False,
        "last_wrong_at": now_iso(),
    }


# 测试环境使用内存种子；生产/日常默认不注入演示假题，避免污染真实知识库。
if os.environ.get("STUDY_REVIEW_TEST_MODE") == "1":
    _seed()
else:
    try:
        load_handbook_seed()
        load_from_db(sys.modules[__name__])
        if settings.enable_demo_seed and not DOCS and not QUESTIONS:
            _seed()
            sync_from_db(sys.modules[__name__])
    except Exception:
        if settings.enable_demo_seed:
            _seed()
