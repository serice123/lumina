from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_documents_list_and_status() -> None:
    r = client.get("/api/documents")
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    assert isinstance(body["data"], list)
    assert body["data"][0]["parse_status"] == "embedded"
    s = client.get("/api/documents/1/status")
    assert s.json()["data"]["generation_status"] == "completed"
    assert client.get("/api/documents/999/status").status_code == 404


def test_questions_flow() -> None:
    r = client.get("/api/questions", params={"type": "qa"})
    assert r.json()["code"] == 0
    assert r.json()["data"]["items"][0]["type"] == "qa"
    assert client.get("/api/questions", params={"type": "fill_blank"}).json()["data"]["items"][0]["type"] == "fill_blank"
    qid = r.json()["data"]["items"][0]["id"]
    a = client.post(f"/api/questions/{qid}/answer", json={"user_answer": "ReAct 将推理与行动结合", "voice_input": False})
    assert a.status_code == 200
    assert "score" in a.json()["data"]
    assert a.json()["data"]["feedback"]["source_name"]


def test_wrong_and_stats() -> None:
    assert client.get("/api/wrong", params={"due_only": True}).json()["code"] == 0
    assert client.post("/api/wrong/1/master").json()["data"]["mastered"] is True
    assert client.get("/api/stats/accuracy", params={"group_by": "type"}).json()["code"] == 0
    assert client.get("/api/stats/weak-points").json()["code"] == 0
    assert client.get("/api/stats/accuracy", params={"group_by": "bad"}).status_code == 400


def test_terms_words_tts_source() -> None:
    assert client.get("/api/terms").json()["code"] == 0
    w = client.get("/api/words").json()["data"][0]
    assert client.get(f"/api/words/{w['id']}/audio").status_code == 200
    assert client.post("/api/tts", json={"text": "hello"}).status_code == 200
    assert client.get("/api/source/1").json()["code"] == 0


def test_legacy_compat() -> None:
    assert client.get("/api/practice/questions", params={"doc_id": "1"}).status_code == 200
    assert client.get("/api/wrong-items").status_code == 200
    assert client.get("/api/retrieval/context", params={"doc_id": "1"}).status_code == 200


def test_api_bugfixes_empty_question_and_limit_bounds() -> None:
    r = client.post("/api/questions", json={})
    assert r.status_code == 400
    assert r.json()["code"] == 1001
    assert "题干" in r.json()["message"]
    update = client.put("/api/questions/2", json={"knowledge_category": "Python", "analysis": "set category"})
    assert update.status_code == 200
    assert update.json()["data"]["knowledge_category"] == "Python"
    update = client.put("/api/questions/2", json={"analysis": "unrelated field edit"})
    assert update.status_code == 200
    assert update.json()["data"]["knowledge_category"] == "Python"
    assert client.get("/api/practice/questions", params={"limit": -1}).status_code == 422
    assert client.get("/api/review-plans/history", params={"limit": -1}).status_code == 422


def test_all_contract_paths_registered() -> None:
    from app.main import app as _app
    paths = {route.path for route in _app.routes}
    expected = {
        "/api/documents", "/api/documents/{document_id}/status",
        "/api/documents/{document_id}/generate", "/api/documents/{document_id}/pause",
        "/api/documents/{document_id}/retry", "/api/documents/{document_id}/file",
        "/api/questions", "/api/questions/{question_id}/answer",
        "/api/questions/{question_id}", "/api/terms", "/api/words",
        "/api/words/{word_id}/audio", "/api/wrong", "/api/wrong/{item_id}/master",
        "/api/stats/accuracy", "/api/stats/weak-points", "/api/source/{document_id}",
        "/api/tts", "/api/health", "/api/answers/{answer_id}/feedback",
    }
    assert expected <= paths


def test_generation_task_aliases() -> None:
    data = client.post("/api/documents/1/generate").json()["data"]
    assert data["doc_id"] == 1 and data["status"] == "generating"
    assert client.post("/api/documents/1/pause").json()["data"]["status"] == "paused"
    assert client.post("/api/documents/1/retry").json()["data"]["status"] == "generating"


def test_question_crud_and_detail() -> None:
    created = client.post("/api/questions", json={"doc_id": 1, "type": "choice", "stem": "测试题", "answer": "A"}).json()["data"]
    qid = created["id"]
    assert client.get(f"/api/questions/{qid}").json()["data"]["stem"] == "测试题"
    assert client.put(f"/api/questions/{qid}", json={"stem": "改后"}).json()["data"]["stem"] == "改后"
    assert client.delete(f"/api/questions/{qid}").json()["code"] == 0


def test_term_word_and_wrong_detail() -> None:
    assert client.get("/api/terms/1").json()["data"]["name"] == "ReAct"
    assert client.get("/api/words/1").json()["data"]["word"] == "reasoning"
    assert client.get("/api/wrong/1").json()["data"]["question"] is not None


def test_weak_points_items_alias() -> None:
    data = client.get("/api/stats/weak-points").json()["data"]
    assert "items" in data and "points" in data


def test_error_code_mapping() -> None:
    assert client.get("/api/documents/999/status").status_code == 404
    assert client.post("/api/questions/999/answer", json={"user_answer": "x"}).status_code == 404
    assert client.post("/api/questions/1/answer", json={"user_answer": ""}).status_code == 400
    assert client.post("/api/documents", files={"file": ("bad.exe", b"x")}).status_code == 415


def test_document_upload_and_file() -> None:
    up = client.post("/api/documents", files={"file": ("note.md", b"# hi")})
    assert up.status_code == 201
    did = up.json()["data"]["id"]
    assert client.get(f"/api/documents/{did}/file").status_code == 200
    assert client.delete(f"/api/documents/{did}").json()["data"]["deleted"] is True



def test_all_contract_paths_registered_extra() -> None:
    paths = {r.path for r in app.routes}
    assert "/api/admin/refresh-from-db" in paths


def test_refresh_from_db_endpoint() -> None:
    r = client.post("/api/admin/refresh-from-db")
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    assert "questions" in body["data"]


def test_retrieval_cache_invalidation() -> None:
    from app.services import hybrid_retrieval_service as hrs

    hrs._TEXT_CACHE.clear()
    hrs._INDEX_CACHE.clear()
    hrs._QA_CACHE.clear()
    hrs._TEXT_CACHE["k"] = object()
    hrs._INDEX_CACHE["k"] = object()
    hrs._QA_CACHE["k"] = object()
    hrs.invalidate_caches()
    assert not hrs._TEXT_CACHE and not hrs._INDEX_CACHE and not hrs._QA_CACHE


def test_wrong_list_supports_full_page_size() -> None:
    r = client.get("/api/wrong", params={"page_size": 100})
    assert r.status_code == 200
    assert isinstance(r.json()["data"], list)


def test_agent_wrong_tool_reports_total_not_item_count() -> None:
    import json

    from app.agent.tools import list_wrong_questions

    result = json.loads(list_wrong_questions.invoke({"limit": 30}))
    assert result["ok"] is True
    assert result["total"] >= result["returned"]
    assert result["returned"] <= 100
    assert "total" in result and "items" in result


def test_agent_wrong_quiz_is_verified() -> None:
    import json

    from app.agent.tools import draw_wrong_book_question
    from app.api import routes

    qid = next(iter(routes.QUESTIONS))
    routes.WRONG_ITEMS[999999] = {
        "id": 999999,
        "user_id": 1,
        "question_id": qid,
        "wrong_count": 1,
        "stage": "stage_1",
        "next_review_at": "2099-01-01T00:00:00",
        "mastered": False,
        "last_wrong_at": "2099-01-01T00:00:00",
    }
    try:
        result = json.loads(draw_wrong_book_question.invoke({}))
        assert result["ok"] is True
        assert result["from_wrong_book"] is True
        assert result["wrong_book"]["wrong_id"] in routes.WRONG_ITEMS
        assert result["wrong_book"]["mastered"] is False
    finally:
        routes.WRONG_ITEMS.pop(999999, None)
