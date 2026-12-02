"""混合检索核心函数单测：分词、BM25、RRF 融合与归一化降级。"""

from fastapi.testclient import TestClient

from app.main import app
from app.services.hybrid_retrieval_service import BM25, _normalize, rrf_fuse, tokenize

client = TestClient(app)


def test_tokenize_mixed_language() -> None:
    tokens = tokenize("Milvus 向量检索 RAG")
    assert "milvus" in tokens
    assert "rag" in tokens
    assert "向量" in tokens
    assert "检索" in tokens


def test_bm25_ranks_relevant_doc_first() -> None:
    corpus = [
        tokenize("Milvus 是一个向量数据库，支持 HNSW 索引"),
        tokenize("今天天气不错，适合出门散步"),
        tokenize("向量检索需要先做 embedding 再做相似度召回"),
    ]
    scores = BM25(corpus).scores("向量检索")
    assert scores[2] > scores[1]
    assert scores[0] > scores[1]


def test_rrf_fuse_prefers_multi_route_hit() -> None:
    fused = rrf_fuse(
        {
            "chunk_dense": [("chunk", 1), ("chunk", 2)],
            "chunk_bm25": [("chunk", 2), ("chunk", 3)],
        }
    )
    assert fused[0]["id"] == 2
    assert fused[0]["rrf_score"] > fused[1]["rrf_score"]


def test_rrf_keeps_route_ranks() -> None:
    fused = rrf_fuse({"qa_dense": [("qa", 9)], "chunk_bm25": [("chunk", 5)]})
    by_key = {(item["kind"], item["id"]): item for item in fused}
    assert by_key[("qa", 9)]["routes"] == {"qa_dense": 1}
    assert by_key[("chunk", 5)]["routes"] == {"chunk_bm25": 1}


def test_normalize_degrade_scores() -> None:
    assert _normalize([0.0, 0.0]) == [0.0, 0.0]
    assert _normalize([2.0, 1.0, 0.5]) == [1.0, 0.5, 0.25]


def test_retrieval_endpoint_rejects_empty_query() -> None:
    response = client.post("/api/retrieval/search", json={"query": "  "})
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == 1001
