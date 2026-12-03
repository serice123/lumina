# 复习与学习网页

个人自用的 AI Agent 复习工具：上传资料，异步出题，作答评分，错题复习，回看原文。

## 项目简介

把学习资料交给本地运行的 AI 工作台，围绕它完成一整套复习闭环：

- 资料上传与解析。支持常见文档格式，自动切分、向量化并入库。
- 异步出题。基于资料内容生成题目，Celery 后台执行，不阻塞主线程。
- 作答评分与反馈。逐题评分，给出分析，错题自动归集。
- 错题复习。按 1 / 3 / 7 天节奏安排复习，掌握后移出队列。
- 原文溯源。每个答案都能回看对应的资料片段。
- 术语与单词。抽取专业术语，生成单词卡与闪卡，支持语音朗读。
- AI 助手。基于 LangGraph 的对话式助手，可触发复习相关操作。
- 复习计划与资讯。制定复习计划，聚合相关资讯文章。

数据默认只存在本机。密钥一律从环境变量读取，不写入仓库。

## 技术架构

| 模块 | 职责 |
| --- | --- |
| `backend/app/api/` | FastAPI 路由，统一契约端点与兼容别名 |
| `backend/app/services/` | 业务逻辑、检索、评分、模型调用 |
| `backend/app/tasks/` | Celery 异步任务：解析、切分、出题 |
| `backend/app/models/` | SQLAlchemy 2 ORM 模型 |
| `backend/app/schemas/` | Pydantic v2 数据模型 |
| `backend/app/agent/` | LangGraph Agent 助手、流式输出 |
| `backend/alembic/` | 数据库迁移脚本 |
| `frontend/src/api/` | 前端 API 客户端 |
| `frontend/src/components/` | 通用与业务组件 |
| `frontend/src/views/` | 页面视图 |
| `docs/` | 需求文档、接口规范、数据字典、流程图 |

后端分层：API 路由 → 业务服务 → Celery 任务 → ORM / Schema。

## 技术栈

- 后端：Python 3.11+、FastAPI、SQLAlchemy 2、Alembic、Celery、LangGraph
- 前端：Vue 3、TypeScript、Vite、Pinia、Vue Router、Naive UI
- 存储：MySQL、Milvus、Redis
- 模型：硅基流动，统一提供 LLM、Embedding、Rerank、TTS

## 快速开始

推荐使用 Python 3.11 或更新版本，Node.js 20.19+ 或 22.12+。生成回答和向量需要硅基流动 API Key。

### 1. 安装依赖

在仓库根目录打开终端：

```bash
cd backend
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt
cd ../frontend
npm install
```

### 2. 配置环境变量

复制示例配置后填写真实值：

```bash
copy .env.example .env
copy frontend/.env.example frontend/.env.local
```

至少填写 `SILICONFLOW_API_KEY`、MySQL 账号密码。其余配置项见下表和 `.env.example`。

### 3. 启动服务

需要先准备 MySQL，并用 Docker 启动 Redis：

```bash
docker compose up -d redis
```

执行数据库迁移：

```bash
cd backend
.venv/Scripts/alembic upgrade head
```

三个终端分别启动后端、Celery Worker、前端：

```bash
# 终端 1：后端 API
cd backend
.venv/Scripts/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1

# 终端 2：Celery Worker
cd backend
.venv/Scripts/celery -A app.tasks.celery_app.celery_app worker -l info

# 终端 3：前端
cd frontend
npm run dev
```

题库以进程内 dict 为真相源，后端必须单 worker 运行。Milvus 未配置时服务层自动降级为内存占位，不阻塞启动。

仓库自带 `backend/app/seed_data/` 宝典种子。后端启动时会自动把缺失的 documents、questions、terms、words 幂等写入 MySQL，已有行不会被覆盖，所以本地答题进度和手工修改会保留。术语和单词来自术语宝典，随启动一起进入术语卡和单词卡。设置 `STUDY_REVIEW_DISABLE_HANDBOOK_SEED=1` 可关闭自动导入。

如需重新生成种子文件，先在包含完整数据的本机执行：

```bash
cd backend
.venv/Scripts/python.exe scripts/export_handbook_seed.py
```

健康检查：http://127.0.0.1:8000/api/health

### 4. 使用流程

上传资料后等待解析完成，进入题目页面作答，查看评分与原文引用。错题会自动进入复习队列，按间隔安排复习。术语与单词页面可生成闪卡并朗读。

## 配置说明

环境变量优先级：进程环境 > 仓库根目录 `.env` > `.env.example` 示例值。

| 配置项 | 默认值 | 作用 |
| --- | --- | --- |
| `SILICONFLOW_API_KEY` | 需填写 | 硅基流动模型调用凭据 |
| `SILICONFLOW_BASE_URL` | https://api.siliconflow.cn/v1 | 兼容 OpenAI 的接口地址 |
| `LLM_MODEL` | Qwen/Qwen2.5-7B-Instruct | 对话与出题模型 |
| `EMBEDDING_MODEL` | BAAI/bge-m3 | 向量模型 |
| `RERANK_MODEL` | BAAI/bge-reranker-v2-m3 | 重排模型 |
| `TTS_MODEL` | fnlp/MOSS-TTSD-v0.5 | 语音合成模型 |
| `MYSQL_*` | localhost / study_review | 数据库连接 |
| `MILVUS_*` | localhost:19530 | 向量库连接 |
| `REDIS_URL` | redis://localhost:6379/0 | 缓存与任务队列 |
| `VITE_API_BASE_URL` | http://127.0.0.1:8000 | 前端请求的后端地址 |

完整配置见 `.env.example`。

## 验证

```bash
backend/.venv/Scripts/python.exe -m pytest -q
cd frontend && npm run type-check && npm run build-only
```

## 许可证

本项目采用 MIT 许可证，详见 LICENSE。

## 致谢

感谢硅基流动提供的模型服务，以及 FastAPI、Vue、LangGraph、Celery 等开源项目。
