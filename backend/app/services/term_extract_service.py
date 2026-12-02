"""Extract terms/words from document text with handbook lexicon as reference."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.services import llm_service, term_service, word_service
from app.core.config import settings

HANDBOOK_PATH = Path(__file__).resolve().parents[3] / "data" / "shuyu_terms.json"


@lru_cache(maxsize=1)
def load_handbook_lexicon() -> list[dict[str, Any]]:
    if not HANDBOOK_PATH.exists():
        return []
    try:
        payload = json.loads(HANDBOOK_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []
    items = payload.get("items") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict) and item.get("name")]


def handbook_names() -> list[str]:
    return [str(item.get("name") or "").strip() for item in load_handbook_lexicon() if item.get("name")]


def match_handbook_terms(text: str) -> list[dict[str, Any]]:
    """Deterministic match: find handbook terms that appear in the document text."""
    blob = text or ""
    hits: list[dict[str, Any]] = []
    seen: set[str] = set()
    # Longer names first to prefer RAG（检索增强生成） over RAG
    lexicon = sorted(load_handbook_lexicon(), key=lambda x: len(str(x.get("name") or "")), reverse=True)
    for item in lexicon:
        name = str(item.get("name") or "").strip()
        if not name or name in seen:
            continue
        zh = str(item.get("name_zh") or "").strip()
        en = str(item.get("name_en") or "").strip()
        patterns = [name]
        if zh and zh != name:
            patterns.append(zh)
        if en and en != name:
            patterns.append(en)
        matched = False
        for pat in patterns:
            if len(pat) <= 1:
                continue
            if re.search(r"[A-Za-z]", pat):
                if re.search(rf"(?<![A-Za-z0-9]){re.escape(pat)}(?![A-Za-z0-9])", blob, flags=re.I):
                    matched = True
                    break
            elif pat in blob:
                matched = True
                break
        if matched:
            seen.add(name)
            hits.append(item)
    return hits


def llm_extract_terms(content: str, *, limit: int = 20) -> list[dict[str, Any]]:
    lexicon = handbook_names()[:80]
    prompt = (
        "从原文提取重点「AI/工程术语」和「英文单词」。优先匹配术语宝典词表中的条目；"
        "也可补充原文明确出现且重要的新词。只输出 JSON：\n"
        '{"terms":[{"name":"术语名","definition":"一句话释义","from_handbook":true}],'
        '"words":[{"word":"English","phonetic":"/.../","meaning":"中文释义"}]}\n'
        f"最多各 {limit} 条。术语宝典参考词表：{json.dumps(lexicon, ensure_ascii=False)}\n"
        f"原文：\n{content[:6000]}"
    )
    payload = llm_service.invoke_json(prompt)
    terms = payload.get("terms") if isinstance(payload.get("terms"), list) else []
    words = payload.get("words") if isinstance(payload.get("words"), list) else []
    return {
        "terms": [t for t in terms if isinstance(t, dict) and str(t.get("name") or "").strip()],
        "words": [w for w in words if isinstance(w, dict) and str(w.get("word") or "").strip()],
    }  # type: ignore[return-value]


def extract_and_persist(
    db: Session,
    *,
    document_id: int,
    content: str,
    source_ref: dict[str, Any] | None = None,
    user_id: int = settings.default_user_id,
) -> dict[str, int]:
    """Match handbook terms + LLM extract, then upsert into MySQL."""
    source = dict(source_ref or {})
    source.setdefault("doc_id", document_id)

    created_terms = 0
    created_words = 0

    for item in match_handbook_terms(content):
        term_service.upsert_term(
            db,
            doc_id=document_id,
            name=str(item["name"]),
            definition=str(item.get("definition") or item["name"]),
            source_ref={
                **source,
                "category": item.get("category"),
                "handbook_id": item.get("id"),
                "origin": "handbook_match",
            },
            user_id=user_id,
        )
        created_terms += 1
        en = item.get("name_en")
        if en and re.search(r"[A-Za-z]", str(en)):
            word_service.upsert_word(
                db,
                doc_id=document_id,
                word=str(en).strip(),
                phonetic=None,
                meaning=str(item.get("definition") or "")[:500],
                user_id=user_id,
                generate_audio=False,
            )
            created_words += 1

    try:
        extracted = llm_extract_terms(content)
    except Exception:
        extracted = {"terms": [], "words": []}

    for item in extracted.get("terms") or []:
        name = str(item.get("name") or "").strip()
        definition = str(item.get("definition") or "").strip() or name
        if not name:
            continue
        term_service.upsert_term(
            db,
            doc_id=document_id,
            name=name,
            definition=definition,
            source_ref={**source, "origin": "llm_extract"},
            user_id=user_id,
        )
        created_terms += 1

    for item in extracted.get("words") or []:
        word = str(item.get("word") or "").strip()
        if not word or not re.search(r"[A-Za-z]", word):
            continue
        word_service.upsert_word(
            db,
            doc_id=document_id,
            word=word,
            phonetic=(str(item.get("phonetic") or "").strip() or None),
            meaning=(str(item.get("meaning") or "").strip() or None),
            user_id=user_id,
            generate_audio=False,
        )
        created_words += 1

    return {"terms": created_terms, "words": created_words}
