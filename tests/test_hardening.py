"""Unit tests for production hardening: LRU cache, upload limits, CORS, and rate limiting."""

import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

os.environ.setdefault("GEMINI_API_KEY", "test-key")

from app.api.rate_limit import SlidingWindowRateLimiter
from app.api.schemas import RepositoryUploadRequest
from app.core.config import Settings
from app.repositories.models import Repository
from app.retrieval.service import RetrievalService


def test_cors_origin_list_parsing():
    cfg = Settings(
        gemini_api_key="test-key",
        cors_origins="https://app.example.com, http://localhost:8080 , ",
    )
    assert cfg.cors_origin_list == ["https://app.example.com", "http://localhost:8080"]


def test_upload_request_rejects_excessive_file_count(monkeypatch):
    from app.api import schemas

    monkeypatch.setattr(schemas.settings, "max_upload_files", 2)
    with pytest.raises(ValidationError, match="Too many files"):
        RepositoryUploadRequest(
            project_name="demo",
            files=[
                {"path": "a.py", "content": "x = 1"},
                {"path": "b.py", "content": "x = 2"},
                {"path": "c.py", "content": "x = 3"},
            ],
        )


def test_upload_request_rejects_excessive_total_bytes(monkeypatch):
    from app.api import schemas

    monkeypatch.setattr(schemas.settings, "max_upload_total_bytes", 10)
    with pytest.raises(ValidationError, match="Total upload size"):
        RepositoryUploadRequest(
            project_name="demo",
            files=[{"path": "a.py", "content": "x" * 11}],
        )


def test_rate_limiter_blocks_after_limit():
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    limiter.check("127.0.0.1:/query")
    limiter.check("127.0.0.1:/query")

    with pytest.raises(HTTPException) as exc_info:
        limiter.check("127.0.0.1:/query")
    assert exc_info.value.status_code == 429
    assert "Retry-After" in exc_info.value.headers


def test_retrieval_service_lru_cache_eviction(tmp_path: Path):
    svc = RetrievalService(
        repository_loader=SimpleNamespace(
            discover_files=lambda _repo: [],
            build_code_files=lambda _repo, _files: [],
        ),
        embedding_service=SimpleNamespace(),
        vector_store=SimpleNamespace(),
        retriever=SimpleNamespace(),
        reranker=SimpleNamespace(),
        max_cache_size=2,
    )

    repo1 = Repository(id=uuid4(), url="https://github.com/a/1", path=tmp_path)
    repo2 = Repository(id=uuid4(), url="https://github.com/a/2", path=tmp_path)
    repo3 = Repository(id=uuid4(), url="https://github.com/a/3", path=tmp_path)

    p1 = svc.build_pipeline(repo1)
    p2 = svc.build_pipeline(repo2)
    # Touch repo1 so repo2 becomes least-recently-used
    assert svc.build_pipeline(repo1) is p1
    # Adding repo3 should evict repo2
    p3 = svc.build_pipeline(repo3)

    assert str(repo1.id) in svc._pipeline_cache
    assert str(repo2.id) not in svc._pipeline_cache
    assert str(repo3.id) in svc._pipeline_cache
    assert p3 is not p2
