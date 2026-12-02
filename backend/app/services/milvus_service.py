"""Milvus collection helpers for document chunks."""

from __future__ import annotations

import json
from typing import Any

from app.core.config import settings

_COLLECTION = None
_FIELDS = ("doc_id", "user_id", "chunk_index", "source", "page", "paragraph", "embedding")


def _schema():
    from pymilvus import DataType, FieldSchema, CollectionSchema

    fields = [
        FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=False),
        FieldSchema(name="doc_id", dtype=DataType.INT64),
        FieldSchema(name="user_id", dtype=DataType.INT64),
        FieldSchema(name="chunk_index", dtype=DataType.INT32),
        FieldSchema(name="source", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(name="page", dtype=DataType.INT32),
        FieldSchema(name="paragraph", dtype=DataType.INT32),
        FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=settings.embedding_dim),
    ]
    return CollectionSchema(fields, description="document chunk embeddings")


def get_collection():
    """Connect lazily and return the configured collection."""
    global _COLLECTION
    if _COLLECTION is not None:
        return _COLLECTION
    from pymilvus import Collection, connections, utility

    connections.connect(
        alias="default",
        host=settings.milvus_host,
        port=str(settings.milvus_port),
        timeout=5,
    )
    name = settings.milvus_collection
    if name in utility.list_collections():
        collection = Collection(name)
    else:
        collection = Collection(name=name, schema=_schema())
        collection.create_index(
            field_name="embedding",
            index_params={
                "index_type": "HNSW",
                "metric_type": "COSINE",
                "params": {"M": 16, "efConstruction": 200},
            },
        )
    collection.load()
    _COLLECTION = collection
    return collection


def reset_collection_cache() -> None:
    global _COLLECTION
    _COLLECTION = None


def build_metadata(chunk: dict[str, Any], *, doc_id: int, user_id: int = settings.default_user_id, source: str = "") -> dict[str, Any]:
    return {
        "doc_id": int(doc_id),
        "user_id": int(user_id),
        "chunk_index": int(chunk.get("chunk_index", 0)),
        "source": chunk.get("source") or source,
        "page": int(chunk.get("page") if chunk.get("page") is not None else -1),
        "paragraph": int(chunk.get("paragraph") if chunk.get("paragraph") is not None else -1),
    }


def upsert_chunks(
    chunks: list[dict[str, Any]],
    vectors: list[list[float]],
    *,
    doc_id: int,
    user_id: int = settings.default_user_id,
    source: str = "",
) -> dict:
    """Insert or update chunk vectors; returns Milvus mutation summary."""
    if len(chunks) != len(vectors):
        raise ValueError("chunks and vectors length mismatch")
    if not chunks:
        return {"upserted": 0}
    collection = get_collection()
    ids = [int(chunk["id"]) for chunk in chunks]
    metadata = [build_metadata(chunk, doc_id=doc_id, user_id=user_id, source=source) for chunk in chunks]
    entities = [
        ids,
        [m["doc_id"] for m in metadata],
        [m["user_id"] for m in metadata],
        [m["chunk_index"] for m in metadata],
        [m["source"] for m in metadata],
        [m["page"] for m in metadata],
        [m["paragraph"] for m in metadata],
        list(vectors),
    ]
    collection.upsert(entities)
    collection.flush()
    return {"upserted": len(ids)}


def search(
    vector: list[float],
    *,
    limit: int = 5,
    doc_id: int | None = None,
    user_id: int = settings.default_user_id,
) -> list[dict[str, Any]]:
    """Return nearest chunk metadata with similarity score."""
    collection = get_collection()
    expression = "user_id == " + str(int(user_id))
    if doc_id is not None:
        expression += " && doc_id == " + str(int(doc_id))
    results = collection.search(
        data=[list(vector)],
        anns_field="embedding",
        param={"metric_type": "COSINE", "params": {"ef": 64}},
        limit=max(1, int(limit)),
        expr=expression,
        output_fields=list(_FIELDS),
    )
    hits: list[dict[str, Any]] = []
    for row in results[0] if results else []:
        entity = row.entity
        page = entity.get("page")
        paragraph = entity.get("paragraph")
        hits.append(
            {
                "id": int(getattr(entity, "id", row.id)),
                "score": float(row.distance),
                "doc_id": int(entity.get("doc_id") or 0),
                "user_id": int(entity.get("user_id") or 0),
                "chunk_index": int(entity.get("chunk_index") or 0),
                "source": entity.get("source"),
                "page": int(page) if page is not None else -1,
                "paragraph": int(paragraph) if paragraph is not None else -1,
            }
        )
    return hits


def delete_document(doc_id: int, user_id: int = settings.default_user_id) -> dict:
    collection = get_collection()
    expression = "doc_id == " + str(int(doc_id)) + " && user_id == " + str(int(user_id))
    result = collection.delete(expression)
    return {"deleted": getattr(result, "delete_count", 0)}


def serialize_metadata(metadata: dict[str, Any]) -> str:
    return json.dumps(metadata, ensure_ascii=False, sort_keys=True)
