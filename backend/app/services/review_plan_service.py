"""复习计划：生成候选方案、激活、取消、条目进度。"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import or_, select

from app.core.database import SessionLocal
from app.models.review_plan import ReviewPlan, ReviewPlanItem
from app.models.term import Term
from app.models.term_weakness import TermWeakness
from app.core.config import settings

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _today() -> date:
    return datetime.now().astimezone().date()


def _category(question: dict | None) -> str:
    from app.api.routes import question_category

    return question_category(question)


def _stem(question: dict | None, fallback: str = "题目") -> str:
    if not question:
        return fallback
    text = str(question.get("stem") or question.get("question") or "").strip()
    return (text[:80] + "…") if len(text) > 80 else (text or fallback)


def _estimate(item_type: str, question: dict | None = None) -> int:
    if item_type == "term_review":
        return 1
    if item_type == "wrong_question":
        return 3
    qtype = str((question or {}).get("type") or "")
    if qtype == "choice":
        return 2
    if qtype == "fill_blank":
        return 2
    return 3


def _pool(*, user_id: int = settings.default_user_id) -> dict[str, list[dict[str, Any]]]:
    from app.api import routes
    from app.db_store import load_from_db

    load_from_db(routes)

    wrongs: list[dict[str, Any]] = []
    for item in routes.WRONG_ITEMS.values():
        if int(item.get("user_id") or 1) != int(user_id):
            continue
        if item.get("mastered"):
            continue
        q = routes.QUESTIONS.get(int(item["question_id"]))
        wrongs.append(
            {
                "item_type": "wrong_question",
                "target_id": int(item["id"]),
                "title": _stem(q, f"错题 #{item['id']}"),
                "knowledge_category": _category(q),
                "estimated_minutes": _estimate("wrong_question", q),
                "doc_id": int(q["doc_id"]) if q and q.get("doc_id") is not None else None,
                "question_id": int(item["question_id"]),
                "wrong_count": int(item.get("wrong_count") or 1),
            }
        )
    wrongs.sort(key=lambda x: (-x["wrong_count"], x["target_id"]))

    recent_doc_ids: set[int] = set()
    cutoff = _utcnow() - timedelta(days=14)
    for doc in routes.DOCS.values():
        if int(doc.get("user_id") or 1) != int(user_id):
            continue
        st = doc.get("study_time")
        if not st:
            continue
        try:
            if isinstance(st, str):
                st_dt = datetime.fromisoformat(st.replace("Z", "+00:00")).replace(tzinfo=None)
            else:
                st_dt = st.replace(tzinfo=None) if getattr(st, "tzinfo", None) else st
            if st_dt >= cutoff:
                recent_doc_ids.add(int(doc["id"]))
        except Exception:
            continue

    quizzes: list[dict[str, Any]] = []
    for q in routes.QUESTIONS.values():
        if int(q.get("user_id") or 1) != int(user_id):
            continue
        if not q.get("is_active", True):
            continue
        if q.get("mastered"):
            continue
        doc_id = int(q.get("doc_id") or 0)
        score = 2 if doc_id in recent_doc_ids else 0
        if str(q.get("type") or "") == "choice":
            score += 1
        quizzes.append(
            {
                "item_type": "quiz",
                "target_id": int(q["id"]),
                "title": _stem(q),
                "knowledge_category": _category(q),
                "estimated_minutes": _estimate("quiz", q),
                "doc_id": doc_id or None,
                "score": score,
                "qtype": str(q.get("type") or ""),
            }
        )
    quizzes.sort(key=lambda x: (-x["score"], x["target_id"]))

    terms: list[dict[str, Any]] = []
    seen_term_ids: set[int] = set()
    db = SessionLocal()
    try:
        weakness_rows = db.scalars(
            select(TermWeakness)
            .where(TermWeakness.user_id == user_id)
            .order_by(TermWeakness.wrong_count.desc(), TermWeakness.updated_at.desc())
            .limit(40)
        ).all()
        for row in weakness_rows:
            term = db.scalars(
                select(Term).where(Term.user_id == user_id, Term.name == row.term_name)
            ).first()
            if not term or term.id in seen_term_ids:
                continue
            seen_term_ids.add(int(term.id))
            terms.append(
                {
                    "item_type": "term_review",
                    "target_id": int(term.id),
                    "title": term.name,
                    "knowledge_category": "术语",
                    "estimated_minutes": 1,
                    "doc_id": int(term.doc_id) if term.doc_id is not None else None,
                    "extra": (term.definition or "")[:120],
                }
            )
        if len(terms) < 8:
            for term in routes.TERMS.values():
                if int(term.get("user_id") or 1) != int(user_id):
                    continue
                tid = int(term["id"])
                if tid in seen_term_ids:
                    continue
                seen_term_ids.add(tid)
                terms.append(
                    {
                        "item_type": "term_review",
                        "target_id": tid,
                        "title": str(term.get("name") or f"术语 #{tid}"),
                        "knowledge_category": "术语",
                        "estimated_minutes": 1,
                        "doc_id": int(term["doc_id"]) if term.get("doc_id") is not None else None,
                        "extra": str(term.get("definition") or "")[:120],
                    }
                )
                if len(terms) >= 12:
                    break
    finally:
        db.close()

    return {"wrongs": wrongs, "quizzes": quizzes, "terms": terms}


def _content_key(item: dict[str, Any]) -> tuple[str, int]:
    """跨方案去重键：同一道题（含错题）或同一术语只算一份知识。"""
    itype = str(item.get("item_type") or "")
    if itype == "term_review":
        return ("term", int(item["target_id"]))
    if itype == "wrong_question":
        qid = item.get("question_id")
        if qid is not None:
            return ("question", int(qid))
        return ("wrong", int(item["target_id"]))
    return ("question", int(item["target_id"]))


def _content_key_from_stored(
    *,
    item_type: str,
    target_id: int,
    question_id_by_wrong: dict[int, int] | None = None,
) -> tuple[str, int]:
    if item_type == "term_review":
        return ("term", int(target_id))
    if item_type == "wrong_question":
        qid = (question_id_by_wrong or {}).get(int(target_id))
        if qid is not None:
            return ("question", int(qid))
        return ("wrong", int(target_id))
    return ("question", int(target_id))


def _wrong_question_map(*, user_id: int = settings.default_user_id) -> dict[int, int]:
    try:
        from app.api import routes
        from app.db_store import load_from_db

        load_from_db(routes)
        out: dict[int, int] = {}
        for w in routes.WRONG_ITEMS.values():
            if int(w.get("user_id") or 1) != int(user_id):
                continue
            out[int(w["id"])] = int(w["question_id"])
        return out
    except Exception:
        return {}


def _pick(
    items: list[dict[str, Any]],
    n: int,
    used_content: set[tuple[str, int]],
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in items:
        key = _content_key(item)
        if key in used_content:
            continue
        used_content.add(key)
        out.append(item)
        if len(out) >= n:
            break
    return out


def _available_count(items: list[dict[str, Any]], used_content: set[tuple[str, int]]) -> int:
    return sum(1 for item in items if _content_key(item) not in used_content)


def _build_strategies(
    pool: dict[str, list[dict[str, Any]]],
    *,
    reserved: set[tuple[str, int]] | None = None,
) -> list[dict[str, Any]]:
    wrongs = pool["wrongs"]
    quizzes = pool["quizzes"]
    terms = pool["terms"]
    choice_quizzes = [q for q in quizzes if q.get("qtype") == "choice"] or quizzes

    # 先按特长占坑，再拼回展示顺序，避免三套方案抢同一批知识
    specs = [
        {
            "strategy_key": "wrong_focus",
            "title": "错题攻坚型",
            "focus_label": "集中攻克薄弱点",
            "recipe": [
                ("wrong_question", 7),
                ("quiz", 3),
            ],
        },
        {
            "strategy_key": "quick",
            "title": "快速回顾型",
            "focus_label": "10–15 分钟高效过一遍",
            "recipe": [
                ("term_review", 6),
                ("quiz", 6),
            ],
        },
        {
            "strategy_key": "balanced",
            "title": "均衡型",
            "focus_label": "错题 + 新知 + 术语",
            "recipe": [
                ("wrong_question", 4),
                ("quiz", 4),
                ("term_review", 4),
            ],
        },
    ]

    source_map = {
        "wrong_question": wrongs,
        "quiz": quizzes,
        "term_review": terms,
    }
    used_content: set[tuple[str, int]] = set(reserved or ())
    plans: list[dict[str, Any]] = []
    for spec in specs:
        items: list[dict[str, Any]] = []
        for item_type, want in spec["recipe"]:
            src = choice_quizzes if (spec["strategy_key"] == "quick" and item_type == "quiz") else source_map[item_type]
            count = min(want, _available_count(src, used_content))
            if count <= 0:
                continue
            picked = _pick(src, count, used_content)
            # 仅同类型补齐，禁止跨类型把已占用知识再塞进来
            if len(picked) < count:
                picked.extend(_pick(src, count - len(picked), used_content))
            items.extend(picked)
        if not items:
            continue
        if spec["strategy_key"] == "quick":
            total = 0
            trimmed: list[dict[str, Any]] = []
            released: list[dict[str, Any]] = []
            for item in items:
                if total >= 15:
                    released.append(item)
                    continue
                trimmed.append(item)
                total += int(item["estimated_minutes"])
            # 未纳入快速方案的条目归还知识池，供后续均衡型使用
            for item in released:
                used_content.discard(_content_key(item))
            items = trimmed or items[:5]
        plans.append({**spec, "items": items})

    order = {"balanced": 0, "wrong_focus": 1, "quick": 2}
    plans.sort(key=lambda p: order.get(str(p["strategy_key"]), 99))
    return plans


def _active_content_keys(*, user_id: int, plan_date: date) -> set[tuple[str, int]]:
    active = get_active_plan(user_id=user_id, plan_date=plan_date)
    if not active:
        return set()
    qmap = _wrong_question_map(user_id=user_id)
    keys: set[tuple[str, int]] = set()
    for item in active.get("items") or []:
        keys.add(
            _content_key_from_stored(
                item_type=str(item.get("item_type") or ""),
                target_id=int(item.get("target_id") or 0),
                question_id_by_wrong=qmap,
            )
        )
    return keys


def _item_to_dict(row: ReviewPlanItem) -> dict[str, Any]:
    return {
        "id": row.id,
        "plan_id": row.plan_id,
        "item_type": row.item_type,
        "target_id": row.target_id,
        "title": row.title,
        "knowledge_category": row.knowledge_category,
        "estimated_minutes": row.estimated_minutes,
        "sort_order": row.sort_order,
        "status": row.status,
        "doc_id": row.doc_id,
        "extra": row.extra,
    }


def _plan_to_dict(row: ReviewPlan, items: list[ReviewPlanItem] | None = None) -> dict[str, Any]:
    item_dicts = [_item_to_dict(i) for i in (items or [])]
    item_dicts.sort(key=lambda x: int(x["sort_order"]))
    total_minutes = sum(int(i["estimated_minutes"] or 0) for i in item_dicts)
    categories = sorted(
        {
            str(i["knowledge_category"])
            for i in item_dicts
            if i.get("knowledge_category")
        }
    )
    done = sum(1 for i in item_dicts if i["status"] == "done")
    skipped = sum(1 for i in item_dicts if i["status"] == "skipped")
    pending = sum(1 for i in item_dicts if i["status"] == "pending")
    return {
        "id": row.id,
        "plan_date": row.plan_date.isoformat(),
        "plan_type": row.plan_type,
        "status": row.status,
        "generated_by": row.generated_by,
        "strategy_key": row.strategy_key,
        "title": row.title,
        "focus_label": row.focus_label,
        "created_at": row.created_at.isoformat(timespec="seconds") if row.created_at else None,
        "activated_at": row.activated_at.isoformat(timespec="seconds") if row.activated_at else None,
        "completed_at": row.completed_at.isoformat(timespec="seconds") if row.completed_at else None,
        "item_count": len(item_dicts),
        "total_minutes": total_minutes,
        "categories": categories,
        "progress": {
            "done": done,
            "skipped": skipped,
            "pending": pending,
            "total": len(item_dicts),
            "completion_rate": round(done / len(item_dicts), 2) if item_dicts else 0,
        },
        "items": item_dicts,
    }


def _load_items(db, plan_ids: list[int]) -> dict[int, list[ReviewPlanItem]]:
    if not plan_ids:
        return {}
    rows = db.scalars(
        select(ReviewPlanItem).where(ReviewPlanItem.plan_id.in_(plan_ids))
    ).all()
    grouped: dict[int, list[ReviewPlanItem]] = {pid: [] for pid in plan_ids}
    for row in rows:
        grouped.setdefault(int(row.plan_id), []).append(row)
    return grouped


def get_plan(plan_id: int, *, user_id: int = settings.default_user_id) -> dict[str, Any] | None:
    db = SessionLocal()
    try:
        row = db.get(ReviewPlan, plan_id)
        if row is None or int(row.user_id) != int(user_id):
            return None
        items = db.scalars(select(ReviewPlanItem).where(ReviewPlanItem.plan_id == plan_id)).all()
        return _plan_to_dict(row, list(items))
    finally:
        db.close()


def get_active_plan(*, user_id: int = settings.default_user_id, plan_date: date | None = None) -> dict[str, Any] | None:
    day = plan_date or _today()
    db = SessionLocal()
    try:
        row = db.scalars(
            select(ReviewPlan)
            .where(
                ReviewPlan.user_id == user_id,
                ReviewPlan.plan_date == day,
                ReviewPlan.status == "active",
            )
            .order_by(ReviewPlan.activated_at.desc())
        ).first()
        if not row:
            return None
        items = db.scalars(select(ReviewPlanItem).where(ReviewPlanItem.plan_id == row.id)).all()
        return _plan_to_dict(row, list(items))
    finally:
        db.close()


def list_today_candidates(*, user_id: int = settings.default_user_id, plan_date: date | None = None) -> list[dict[str, Any]]:
    day = plan_date or _today()
    db = SessionLocal()
    try:
        rows = db.scalars(
            select(ReviewPlan)
            .where(
                ReviewPlan.user_id == user_id,
                ReviewPlan.plan_date == day,
                ReviewPlan.status.in_(("pending", "active")),
            )
            .order_by(ReviewPlan.created_at.desc())
        ).all()
        grouped = _load_items(db, [int(r.id) for r in rows])
        return [_plan_to_dict(r, grouped.get(int(r.id), [])) for r in rows]
    finally:
        db.close()


def cleanup_unused_candidates(*, user_id: int = settings.default_user_id) -> int:
    """清掉从未激活过的废弃候选（选了一套后其余未选用的），避免污染近期列表。"""
    db = SessionLocal()
    try:
        rows = db.scalars(
            select(ReviewPlan).where(
                ReviewPlan.user_id == user_id,
                ReviewPlan.status == "abandoned",
                ReviewPlan.activated_at.is_(None),
            )
        ).all()
        count = 0
        for row in rows:
            db.query(ReviewPlanItem).filter(ReviewPlanItem.plan_id == row.id).delete(synchronize_session=False)
            db.delete(row)
            count += 1
        if count:
            db.commit()
        return count
    finally:
        db.close()


def list_history(*, user_id: int = settings.default_user_id, limit: int = 14) -> list[dict[str, Any]]:
    """只保留真正执行过的计划：进行中 / 已完成 / 激活后取消。未选用的候选不进历史。"""
    cleanup_unused_candidates(user_id=user_id)
    db = SessionLocal()
    try:
        rows = db.scalars(
            select(ReviewPlan)
            .where(
                ReviewPlan.user_id == user_id,
                ReviewPlan.status.in_(("completed", "abandoned", "active")),
                # 未激活就 abandoned 的是未选用候选，不展示
                or_(
                    ReviewPlan.status != "abandoned",
                    ReviewPlan.activated_at.is_not(None),
                ),
            )
            .order_by(ReviewPlan.plan_date.desc(), ReviewPlan.created_at.desc())
            .limit(max(1, min(limit, 60)))
        ).all()
        grouped = _load_items(db, [int(r.id) for r in rows])
        return [_plan_to_dict(r, grouped.get(int(r.id), [])) for r in rows]
    finally:
        db.close()


def plan_overview(*, user_id: int = settings.default_user_id, limit: int = 20) -> dict[str, Any]:
    """近期回顾：今日完成、今日取消（曾执行）、主题完成进度。"""
    history = list_history(user_id=user_id, limit=limit)
    today = _today().isoformat()
    today_completed = [p for p in history if p.get("status") == "completed" and p.get("plan_date") == today]
    today_cancelled = [p for p in history if p.get("status") == "abandoned" and p.get("plan_date") == today]
    # 近期执行：进行中 + 已完成；激活后取消单独放 today_cancelled，避免重复
    recent_executed = [p for p in history if p.get("status") in {"active", "completed"}]

    theme_map: dict[str, dict[str, Any]] = {}
    for plan in history:
        for item in plan.get("items") or []:
            cat = str(item.get("knowledge_category") or "未分类").strip() or "未分类"
            bucket = theme_map.setdefault(
                cat,
                {"category": cat, "done": 0, "total": 0, "skipped": 0},
            )
            bucket["total"] += 1
            if item.get("status") == "done":
                bucket["done"] += 1
            elif item.get("status") == "skipped":
                bucket["skipped"] += 1
    themes = sorted(
        theme_map.values(),
        key=lambda x: (-int(x["done"]), -int(x["total"]), str(x["category"])),
    )
    return {
        "plan_date": today,
        "today_completed": today_completed,
        "today_cancelled": today_cancelled,
        "recent": recent_executed,
        "themes": themes[:16],
    }


def generate_plans(
    *,
    user_id: int = settings.default_user_id,
    generated_by: str = "system",
    plan_date: date | None = None,
) -> list[dict[str, Any]]:
    day = plan_date or _today()
    pool = _pool(user_id=user_id)
    # 已激活计划里的知识不再进入新候选，避免同日重复
    reserved = _active_content_keys(user_id=user_id, plan_date=day)
    strategies = _build_strategies(pool, reserved=reserved)
    if not strategies:
        return []

    db = SessionLocal()
    try:
        # 清掉同日未激活候选，保留 active
        old_pending = db.scalars(
            select(ReviewPlan).where(
                ReviewPlan.user_id == user_id,
                ReviewPlan.plan_date == day,
                ReviewPlan.status == "pending",
            )
        ).all()
        for row in old_pending:
            db.query(ReviewPlanItem).filter(ReviewPlanItem.plan_id == row.id).delete()
            db.delete(row)
        db.flush()

        created: list[ReviewPlan] = []
        now = _utcnow()
        for spec in strategies:
            plan = ReviewPlan(
                user_id=user_id,
                plan_date=day,
                plan_type="daily",
                status="pending",
                generated_by=generated_by if generated_by in {"system", "agent"} else "system",
                strategy_key=spec["strategy_key"],
                title=spec["title"],
                focus_label=spec["focus_label"],
                created_at=now,
            )
            db.add(plan)
            db.flush()
            for idx, item in enumerate(spec["items"]):
                db.add(
                    ReviewPlanItem(
                        plan_id=plan.id,
                        item_type=item["item_type"],
                        target_id=int(item["target_id"]),
                        title=str(item.get("title") or "")[:255],
                        knowledge_category=(str(item["knowledge_category"])[:64] if item.get("knowledge_category") else None),
                        estimated_minutes=int(item.get("estimated_minutes") or 2),
                        sort_order=idx,
                        status="pending",
                        doc_id=int(item["doc_id"]) if item.get("doc_id") is not None else None,
                        extra=(str(item.get("extra") or "")[:500] or None),
                    )
                )
            created.append(plan)
        db.commit()
        for plan in created:
            db.refresh(plan)
        grouped = _load_items(db, [int(p.id) for p in created])
        return [_plan_to_dict(p, grouped.get(int(p.id), [])) for p in created]
    finally:
        db.close()


def activate_plan(plan_id: int, *, user_id: int = settings.default_user_id) -> dict[str, Any] | None:
    db = SessionLocal()
    try:
        plan = db.get(ReviewPlan, plan_id)
        if plan is None or int(plan.user_id) != int(user_id):
            return None
        if plan.status not in {"pending", "active"}:
            return None
        now = _utcnow()
        siblings = db.scalars(
            select(ReviewPlan).where(
                ReviewPlan.user_id == user_id,
                ReviewPlan.plan_date == plan.plan_date,
                ReviewPlan.id != plan.id,
                ReviewPlan.status.in_(("pending", "active")),
            )
        ).all()
        for sibling in siblings:
            # 未选用的候选直接删除，不进「已取消」历史
            if sibling.status == "pending" or sibling.activated_at is None:
                db.query(ReviewPlanItem).filter(ReviewPlanItem.plan_id == sibling.id).delete(
                    synchronize_session=False
                )
                db.delete(sibling)
                continue
            sibling.status = "abandoned"
            sibling.completed_at = now
        plan.status = "active"
        plan.activated_at = now
        plan.completed_at = None
        db.commit()
        items = db.scalars(select(ReviewPlanItem).where(ReviewPlanItem.plan_id == plan.id)).all()
        return _plan_to_dict(plan, list(items))
    finally:
        db.close()


def cancel_plan(plan_id: int, *, user_id: int = settings.default_user_id) -> dict[str, Any] | None:
    db = SessionLocal()
    try:
        plan = db.get(ReviewPlan, plan_id)
        if plan is None or int(plan.user_id) != int(user_id):
            return None
        if plan.status not in {"pending", "active"}:
            return None
        plan.status = "abandoned"
        plan.completed_at = _utcnow()
        db.commit()
        items = db.scalars(select(ReviewPlanItem).where(ReviewPlanItem.plan_id == plan.id)).all()
        return _plan_to_dict(plan, list(items))
    finally:
        db.close()


def delete_plan(plan_id: int, *, user_id: int = settings.default_user_id) -> bool:
    """硬删除整份计划及条目。"""
    db = SessionLocal()
    try:
        plan = db.get(ReviewPlan, plan_id)
        if plan is None or int(plan.user_id) != int(user_id):
            return False
        db.query(ReviewPlanItem).filter(ReviewPlanItem.plan_id == plan.id).delete(synchronize_session=False)
        db.delete(plan)
        db.commit()
        return True
    finally:
        db.close()


def _refresh_plan_completion(db, plan: ReviewPlan) -> None:
    items = db.scalars(select(ReviewPlanItem).where(ReviewPlanItem.plan_id == plan.id)).all()
    if not items:
        return
    if all(i.status in {"done", "skipped"} for i in items):
        plan.status = "completed"
        plan.completed_at = _utcnow()


def update_item_status(
    item_id: int,
    status: str,
    *,
    user_id: int = settings.default_user_id,
) -> dict[str, Any] | None:
    if status not in {"pending", "done", "skipped"}:
        raise ValueError("非法条目状态")
    db = SessionLocal()
    try:
        item = db.get(ReviewPlanItem, item_id)
        if item is None:
            return None
        plan = db.get(ReviewPlan, item.plan_id)
        if plan is None or int(plan.user_id) != int(user_id):
            return None
        item.status = status
        if plan.status == "active":
            _refresh_plan_completion(db, plan)
        db.commit()
        items = db.scalars(select(ReviewPlanItem).where(ReviewPlanItem.plan_id == plan.id)).all()
        return _plan_to_dict(plan, list(items))
    finally:
        db.close()


def remove_item(item_id: int, *, user_id: int = settings.default_user_id) -> dict[str, Any] | None:
    db = SessionLocal()
    try:
        item = db.get(ReviewPlanItem, item_id)
        if item is None:
            return None
        plan = db.get(ReviewPlan, item.plan_id)
        if plan is None or int(plan.user_id) != int(user_id):
            return None
        if plan.status not in {"pending", "active"}:
            return None
        db.delete(item)
        db.flush()
        remain = db.scalars(select(ReviewPlanItem).where(ReviewPlanItem.plan_id == plan.id)).all()
        for idx, row in enumerate(sorted(remain, key=lambda x: x.sort_order)):
            row.sort_order = idx
        if plan.status == "active":
            _refresh_plan_completion(db, plan)
        db.commit()
        items = db.scalars(select(ReviewPlanItem).where(ReviewPlanItem.plan_id == plan.id)).all()
        return _plan_to_dict(plan, list(items))
    finally:
        db.close()


def mark_done_by_answer(
    *,
    question_id: int,
    wrong_item_id: int | None = None,
    user_id: int = settings.default_user_id,
) -> dict[str, Any] | None:
    """练习/Agent 答完某题后，把今日激活计划中对应条目自动标为 done。

    匹配规则：
    - quiz：target_id == question_id
    - wrong_question：target_id == wrong_item_id，或该错题记录的 question_id 匹配
    答对答错都算「做过」，一律勾完成。
    """
    active = get_active_plan(user_id=user_id)
    if not active or not active.get("items"):
        return None

    wrong_ids: set[int] = set()
    if wrong_item_id is not None:
        wrong_ids.add(int(wrong_item_id))
    try:
        from app.api import routes
        from app.db_store import load_from_db

        load_from_db(routes)
        for w in routes.WRONG_ITEMS.values():
            if int(w.get("question_id") or 0) == int(question_id):
                wrong_ids.add(int(w["id"]))
    except Exception:
        logger.warning("failed to collect wrong ids for question %s", question_id, exc_info=True)

    touched = False
    plan: dict[str, Any] | None = None
    for item in active["items"]:
        if item.get("status") == "done":
            continue
        itype = item.get("item_type")
        tid = int(item.get("target_id") or 0)
        hit = False
        if itype == "quiz" and tid == int(question_id):
            hit = True
        elif itype == "wrong_question" and tid in wrong_ids:
            hit = True
        if not hit:
            continue
        plan = update_item_status(int(item["id"]), "done", user_id=user_id)
        touched = True
        # 刷新 active 快照，避免同一次答题命中多条时状态过期
        if plan:
            active = plan

    return plan if touched else None


def reorder_items(plan_id: int, item_ids: list[int], *, user_id: int = settings.default_user_id) -> dict[str, Any] | None:
    db = SessionLocal()
    try:
        plan = db.get(ReviewPlan, plan_id)
        if plan is None or int(plan.user_id) != int(user_id):
            return None
        items = db.scalars(select(ReviewPlanItem).where(ReviewPlanItem.plan_id == plan_id)).all()
        by_id = {int(i.id): i for i in items}
        if set(item_ids) != set(by_id):
            raise ValueError("条目列表不完整")
        for idx, iid in enumerate(item_ids):
            by_id[int(iid)].sort_order = idx
        db.commit()
        refreshed = db.scalars(select(ReviewPlanItem).where(ReviewPlanItem.plan_id == plan_id)).all()
        return _plan_to_dict(plan, list(refreshed))
    finally:
        db.close()
