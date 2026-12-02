"""复习计划 HTTP API。"""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.services import review_plan_service as svc
from app.core.config import settings

review_plan_router = APIRouter(prefix="/api/review-plans", tags=["review-plans"])


def ok(data: Any = None, message: str = "ok") -> dict:
    return {"code": 0, "message": message, "data": data}


def err(code: int, message: str, http_status: int = 400) -> JSONResponse:
    return JSONResponse(
        status_code=http_status,
        content={"code": code, "message": message, "data": None},
    )


class ItemStatusBody(BaseModel):
    status: str = Field(..., pattern="^(pending|done|skipped)$")


class ReorderBody(BaseModel):
    item_ids: list[int] = Field(..., min_length=1)


@review_plan_router.get("/today")
def today_plans():
    active = svc.get_active_plan(user_id=settings.default_user_id)
    candidates = svc.list_today_candidates(user_id=settings.default_user_id)
    return ok({"active": active, "candidates": candidates, "plan_date": date.today().isoformat()})


@review_plan_router.get("/history")
def history(limit: int = Query(14, ge=1, le=60)):
    return ok(svc.list_history(user_id=settings.default_user_id, limit=limit))


@review_plan_router.get("/overview")
def overview(limit: int = Query(20, ge=1, le=60)):
    return ok(svc.plan_overview(user_id=settings.default_user_id, limit=limit))


@review_plan_router.get("/active")
def active_plan():
    return ok(svc.get_active_plan(user_id=settings.default_user_id))


@review_plan_router.post("/generate")
def generate(generated_by: str = "system"):
    plans = svc.generate_plans(user_id=settings.default_user_id, generated_by=generated_by if generated_by in {"system", "agent"} else "system")
    if not plans:
        return err(1003, "暂无足够的错题/题目/术语数据，无法生成方案")
    return ok(plans)


@review_plan_router.get("/{plan_id}")
def get_plan(plan_id: int):
    row = svc.get_plan(plan_id, user_id=settings.default_user_id)
    if not row:
        return err(1002, "计划不存在", 404)
    return ok(row)


@review_plan_router.post("/{plan_id}/activate")
def activate(plan_id: int):
    row = svc.activate_plan(plan_id, user_id=settings.default_user_id)
    if not row:
        return err(1002, "计划不存在或不可激活", 404)
    return ok(row)


@review_plan_router.post("/{plan_id}/cancel")
def cancel(plan_id: int):
    row = svc.cancel_plan(plan_id, user_id=settings.default_user_id)
    if not row:
        return err(1002, "计划不存在或不可取消", 404)
    return ok(row)


@review_plan_router.delete("/{plan_id}")
def delete_plan(plan_id: int):
    if not svc.delete_plan(plan_id, user_id=settings.default_user_id):
        return err(1002, "计划不存在", 404)
    return ok({"plan_id": plan_id, "deleted": True})


@review_plan_router.patch("/items/{item_id}")
def patch_item(item_id: int, body: ItemStatusBody):
    try:
        row = svc.update_item_status(item_id, body.status, user_id=settings.default_user_id)
    except ValueError as exc:
        return err(1001, str(exc))
    if not row:
        return err(1002, "条目不存在", 404)
    return ok(row)


@review_plan_router.delete("/items/{item_id}")
def delete_item(item_id: int):
    row = svc.remove_item(item_id, user_id=settings.default_user_id)
    if not row:
        return err(1002, "条目不存在或计划不可改", 404)
    return ok(row)


@review_plan_router.put("/{plan_id}/reorder")
def reorder(plan_id: int, body: ReorderBody):
    try:
        row = svc.reorder_items(plan_id, body.item_ids, user_id=settings.default_user_id)
    except ValueError as exc:
        return err(1001, str(exc))
    if not row:
        return err(1002, "计划不存在", 404)
    return ok(row)
