"""LangGraph ReAct Agent 图编译与复用。"""

from __future__ import annotations

from typing import Any

from app.core.config import settings
from app.agent.memory import get_checkpointer
from app.agent.tools import AGENT_TOOLS, SYSTEM_PROMPT

_graph: Any = None
_tools_sig: tuple[str, ...] | None = None


def get_agent_model():
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=settings.agent_llm_model or settings.llm_model,
        base_url=settings.siliconflow_base_url,
        api_key=settings.siliconflow_api_key or "EMPTY",
        temperature=0.2,
        timeout=120,
        max_retries=1,
        max_tokens=4096,
        streaming=True,
    )


async def get_agent_graph():
    global _graph, _tools_sig
    tool_names = tuple(getattr(t, "name", str(t)) for t in AGENT_TOOLS)
    if _graph is not None and _tools_sig == tool_names:
        return _graph
    from langgraph.prebuilt import create_react_agent

    checkpointer = await get_checkpointer()
    _graph = create_react_agent(
        get_agent_model(),
        tools=AGENT_TOOLS,
        prompt=SYSTEM_PROMPT,
        checkpointer=checkpointer,
    )
    _tools_sig = tool_names
    return _graph


def reset_agent_graph() -> None:
    global _graph
    _graph = None
