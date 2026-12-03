import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import routes
from app.api.agent_routes import agent_router
from app.api.news_routes import news_router
from app.api.review_plan_routes import review_plan_router
from app.api.routes import api_router
from app.core.config import settings

# 仓库自带的宝典种子和旧版离线题库都会在导入 routes 时处理。
# 这里保留旧注释仅为说明历史链路。
try:
    from app.seed_baodian import load_seed
    _seeded = load_seed(routes.DOCS, routes.QUESTIONS)
except Exception as exc:
    _seeded = 0
    print(f"[startup] seed_baodian load failed: {exc}", flush=True)
    traceback.print_exc()

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时重置 agent 图并启动新闻调度，关闭时停止调度。"""
    try:
        from app.agent.graph import reset_agent_graph

        reset_agent_graph()
    except Exception as exc:
        print(f"[startup] reset_agent_graph failed: {exc}", flush=True)
        traceback.print_exc()
    # AI 新闻：启动即同步一次，之后按配置间隔轮询
    try:
        from app.services.news_scheduler import start_scheduler

        start_scheduler()
    except Exception as exc:
        print(f"[startup] start_scheduler failed: {exc}", flush=True)
        traceback.print_exc()
    yield
    try:
        from app.services.news_scheduler import stop_scheduler

        stop_scheduler()
    except Exception as exc:
        print(f"[shutdown] stop_scheduler failed: {exc}", flush=True)
        traceback.print_exc()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
app.include_router(agent_router)
app.include_router(review_plan_router)
app.include_router(news_router)


@app.get("/api/health")
def health() -> dict:
    return {"code": 0, "message": "ok", "data": {
        "status": "ok", "app": settings.app_name, "env": settings.app_env,
        "seeded_questions": _seeded,
    }}
