import logging
import uuid
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from app.core.config import settings
from app.main import app
from app.vectorstore.qdrant import QdrantVectorStore


def test_health_and_ready_endpoints():
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/health").json() == {"status": "ok"}

    with patch("app.main.QdrantClient") as mock_qdrant:
        mock_qdrant.return_value.get_collections.return_value = []
        resp = client.get("/ready")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ready"
        assert body["qdrant"] == "ok"


def test_ready_returns_503_when_qdrant_unreachable():
    client = TestClient(app)
    with patch("app.main.QdrantClient", side_effect=ConnectionError("down")):
        resp = client.get("/ready")
        assert resp.status_code == 503


def test_qdrant_rejects_mismatched_vector_size():
    col_name = f"test_codelens_mismatch_{uuid.uuid4().hex}"
    client = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)
    client.create_collection(
        collection_name=col_name,
        vectors_config=VectorParams(size=128, distance=Distance.COSINE),
    )
    try:
        with pytest.raises(ValueError, match="size=128"):
            QdrantVectorStore(collection_name=col_name, vector_size=384)
    finally:
        client.delete_collection(collection_name=col_name)


def test_query_service_logs_timings_and_never_logs_secret(caplog, monkeypatch):
    from app.generation.query_service import QueryService

    secret_val = "SUPER_SECRET_GEMINI_KEY_XYZ"
    monkeypatch.setattr(settings, "gemini_api_key", secret_val)

    class FakePipeline:
        def run(self, query):
            return {"sufficient": True, "context": "ctx", "results": []}

    class FakePromptBuilder:
        def build(self, query, context):
            return {"system": "sys", "user": "usr"}

    class FakeLLM:
        def generate(self, system_prompt, user_prompt):
            return "answer"

    qs = QueryService(FakePipeline(), FakePromptBuilder(), FakeLLM())
    with caplog.at_level(logging.INFO):
        out = qs.answer("test question")

    assert "timings_ms" in out
    assert {"retrieve", "generate", "total"} == set(out["timings_ms"].keys())
    assert "request_id=" in caplog.text
    assert secret_val not in caplog.text
