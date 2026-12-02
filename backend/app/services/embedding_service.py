"""SiliconFlow embeddings through the LangChain OpenAI-compatible adapter."""

from __future__ import annotations

import math

from app.core.config import settings
from app.services.retry import retry_call


def get_embeddings():
    """Create an OpenAIEmbeddings client. Import is lazy so tests run offline."""
    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(
        model=settings.embedding_model,
        base_url=settings.siliconflow_base_url,
        api_key=settings.siliconflow_api_key or "EMPTY",
        check_embedding_ctx_length=False,
    )


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed texts and normalize dimensionality to settings.embedding_dim."""
    if not texts:
        return []
    client = get_embeddings()
    vectors = retry_call(lambda: client.embed_documents(list(texts)))
    dim = int(settings.embedding_dim)
    result: list[list[float]] = []
    for vector in vectors:
        normalized = [float(x) for x in vector[:dim]]
        if len(normalized) < dim:
            normalized.extend([0.0] * (dim - len(normalized)))
        norm = math.sqrt(sum(x * x for x in normalized)) or 1.0
        result.append([x / norm for x in normalized])
    return result


def embed_query(text: str) -> list[float]:
    vectors = embed_texts([text])
    return vectors[0] if vectors else []
