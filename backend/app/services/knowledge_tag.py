"""Heuristic knowledge-category tagging for generated questions."""

from __future__ import annotations

KNOWN_CATEGORIES: list[tuple[str, tuple[str, ...]]] = [
    ("RAG", ("rag", "检索增强", "hybrid search", "重排", "rerank", "召回", "bm25", "ragas")),
    ("LangChain", ("langchain", "langgraph", "lcel", "runnable", "agent executor", "outputparser")),
    ("Agent", ("agent", "react", "tool calling", "工具调用", "multi-agent", "多代理")),
    ("向量数据库", ("milvus", "向量", "embedding", "faiss", "chroma", "vector", "cosine")),
    ("Prompt 工程", ("prompt", "提示词", "few-shot", "system message", "cot", "提示词工程")),
    ("Python", ("python", "装饰器", "gil", "生成器", "不可变", "列表推导")),
    ("Linux", ("linux", "shell", "bash", "chmod", "systemd", "crontab")),
    ("MySQL", ("mysql", "sql", "事务", "索引", "innodb", "隔离级别")),
    ("Redis", ("redis", "缓存", "celery", "broker", "过期策略")),
    ("FastAPI", ("fastapi", "uvicorn", "pydantic", "openapi", "依赖注入")),
    ("Dify", ("dify",)),
    ("NL2SQL", ("nl2sql", "text2sql", "text-to-sql")),
    ("Git协作", ("git ", " git", "merge", "rebase", "cherry-pick", "分支")),
    ("机器学习", ("机器学习", "梯度下降", "过拟合", "特征工程", "监督学")),
    ("大模型通识", ("大模型", "transformer", "token", "预训练", "微调", "lora", "幻觉")),
]


def infer_knowledge_category(*texts: str | None) -> str:
    blob = " ".join(str(text or "") for text in texts).lower()
    for name, keywords in KNOWN_CATEGORIES:
        if any(keyword.lower() in blob for keyword in keywords):
            return name
    return "未分类"


def list_known_categories() -> list[str]:
    return [name for name, _ in KNOWN_CATEGORIES] + ["未分类"]
