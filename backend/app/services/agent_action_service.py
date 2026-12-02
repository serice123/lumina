"""Agent 写操作：待确认队列 + 执行 + 审计日志。"""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any

from app.core.database import SessionLocal
from app.models.agent_audit import AgentAuditLog
from app.core.config import settings

_PENDING: dict[str, dict[str, Any]] = {}
_TTL_SEC = 30 * 60


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _purge_expired() -> None:
    now = time.time()
    dead = [key for key, item in _PENDING.items() if now - float(item.get("created_ts") or 0) > _TTL_SEC]
    for key in dead:
        _PENDING.pop(key, None)


def create_pending(
    *,
    action_type: str,
    target: str,
    payload: dict[str, Any],
    summary: str,
    thread_id: str | None = None,
    user_id: int = settings.default_user_id,
) -> dict[str, Any]:
    _purge_expired()
    action_id = str(uuid.uuid4())
    item = {
        "action_id": action_id,
        "action_type": action_type,
        "target": target,
        "payload": payload,
        "summary": summary,
        "thread_id": thread_id,
        "user_id": user_id,
        "status": "pending",
        "created_ts": time.time(),
    }
    _PENDING[action_id] = item
    return {
        "confirm_required": True,
        "action_id": action_id,
        "action_type": action_type,
        "target": target,
        "summary": summary,
        "impact": _impact_text(action_type),
        "status": "pending",
    }


def get_pending(action_id: str) -> dict[str, Any] | None:
    _purge_expired()
    item = _PENDING.get(action_id)
    if not item or item.get("status") != "pending":
        return None
    return item


def _impact_text(action_type: str) -> str:
    if action_type == "mark_mastered":
        return "将错题标记为已掌握，并从待复习队列移除（答题记录保留）。"
    if action_type == "delete_wrong_question":
        return "从错题本硬删除该条记录，不可恢复（答题记录保留）。"
    if action_type == "activate_review_plan":
        return "将选中方案设为今日激活计划，同日其他候选会标记为已放弃。"
    if action_type == "cancel_review_plan":
        return "取消今日计划，进度保留但不再继续执行。"
    if action_type == "remove_plan_item":
        return "从当前计划中移除该条目，不影响题目/错题本身。"
    return "写操作，请确认后执行。"


def _write_audit(
    *,
    action_id: str,
    action_type: str,
    target: str,
    payload: dict[str, Any] | None,
    result: str,
    detail: str | None,
    thread_id: str | None,
    user_id: int = settings.default_user_id,
) -> None:
    db = SessionLocal()
    try:
        db.add(
            AgentAuditLog(
                user_id=user_id,
                action_id=action_id,
                action_type=action_type,
                target=str(target)[:255],
                payload_json=payload,
                result=result,
                detail=(detail or "")[:2000] or None,
                thread_id=thread_id,
                created_at=_utcnow(),
            )
        )
        db.commit()
    finally:
        db.close()


def _execute_mark_mastered(payload: dict[str, Any]) -> dict[str, Any]:
    from app.api import routes
    from app.db_store import load_from_db, sync_from_db

    load_from_db(routes)
    wrong_id = payload.get("wrong_id")
    question_id = payload.get("question_id")
    item = None
    if wrong_id is not None:
        item = routes.WRONG_ITEMS.get(int(wrong_id))
    if item is None and question_id is not None:
        item = next(
            (w for w in routes.WRONG_ITEMS.values() if int(w.get("question_id") or 0) == int(question_id)),
            None,
        )
    if not item:
        return {"ok": False, "message": "错题不存在"}
    item["mastered"] = True
    item["stage"] = "mastered"
    q = routes.QUESTIONS.get(int(item["question_id"]))
    if q is not None:
        q["mastered"] = True
    sync_from_db(routes)
    return {
        "ok": True,
        "message": "已标记掌握",
        "wrong_id": item["id"],
        "question_id": item["question_id"],
        "mastered": True,
    }


def _execute_delete_wrong(payload: dict[str, Any]) -> dict[str, Any]:
    from app.api import routes
    from app.db_store import load_from_db, sync_from_db, delete_wrong_item

    load_from_db(routes)
    wrong_id = int(payload.get("wrong_id"))
    if wrong_id not in routes.WRONG_ITEMS:
        return {"ok": False, "message": "错题不存在"}
    delete_wrong_item(wrong_id)
    routes.WRONG_ITEMS.pop(wrong_id, None)
    sync_from_db(routes)
    return {"ok": True, "message": "已从错题本删除", "wrong_id": wrong_id, "deleted": True}


def _execute_activate_plan(payload: dict[str, Any]) -> dict[str, Any]:
    from app.services import review_plan_service as plan_svc

    plan_id = int(payload.get("plan_id"))
    row = plan_svc.activate_plan(plan_id, user_id=settings.default_user_id)
    if not row:
        return {"ok": False, "message": "计划不存在或不可激活"}
    return {
        "ok": True,
        "message": f"已激活「{row.get('title')}」，共 {row.get('item_count')} 项，约 {row.get('total_minutes')} 分钟",
        "plan": row,
    }


def _execute_cancel_plan(payload: dict[str, Any]) -> dict[str, Any]:
    from app.services import review_plan_service as plan_svc

    plan_id = int(payload.get("plan_id"))
    row = plan_svc.cancel_plan(plan_id, user_id=settings.default_user_id)
    if not row:
        return {"ok": False, "message": "计划不存在或不可取消"}
    return {"ok": True, "message": f"已取消「{row.get('title')}」", "plan": row}


def _execute_remove_plan_item(payload: dict[str, Any]) -> dict[str, Any]:
    from app.services import review_plan_service as plan_svc

    item_id = int(payload.get("item_id"))
    row = plan_svc.remove_item(item_id, user_id=settings.default_user_id)
    if not row:
        return {"ok": False, "message": "条目不存在或计划不可改"}
    return {"ok": True, "message": "已从计划中移除该条目", "plan": row}


def resolve_action(action_id: str, *, confirmed: bool) -> dict[str, Any]:
    item = get_pending(action_id)
    if not item:
        return {"ok": False, "message": "确认已过期或不存在", "result": "failed"}

    if not confirmed:
        item["status"] = "cancelled"
        _PENDING.pop(action_id, None)
        _write_audit(
            action_id=action_id,
            action_type=item["action_type"],
            target=item["target"],
            payload=item.get("payload"),
            result="cancelled",
            detail="用户取消",
            thread_id=item.get("thread_id"),
            user_id=int(item.get("user_id") or 1),
        )
        return {
            "ok": True,
            "result": "cancelled",
            "message": "已取消操作",
            "action_type": item["action_type"],
            "target": item["target"],
        }

    action_type = item["action_type"]
    try:
        if action_type == "mark_mastered":
            outcome = _execute_mark_mastered(item.get("payload") or {})
        elif action_type == "delete_wrong_question":
            outcome = _execute_delete_wrong(item.get("payload") or {})
        elif action_type == "activate_review_plan":
            outcome = _execute_activate_plan(item.get("payload") or {})
        elif action_type == "cancel_review_plan":
            outcome = _execute_cancel_plan(item.get("payload") or {})
        elif action_type == "remove_plan_item":
            outcome = _execute_remove_plan_item(item.get("payload") or {})
        else:
            outcome = {"ok": False, "message": f"未知操作类型：{action_type}"}
    except Exception as exc:
        outcome = {"ok": False, "message": str(exc)}

    result = "confirmed" if outcome.get("ok") else "failed"
    item["status"] = result
    _PENDING.pop(action_id, None)
    _write_audit(
        action_id=action_id,
        action_type=action_type,
        target=item["target"],
        payload=item.get("payload"),
        result=result,
        detail=str(outcome.get("message") or ""),
        thread_id=item.get("thread_id"),
        user_id=int(item.get("user_id") or 1),
    )
    return {
        "ok": bool(outcome.get("ok")),
        "result": result,
        "message": outcome.get("message") or "",
        "action_type": action_type,
        "target": item["target"],
        "data": outcome,
    }
