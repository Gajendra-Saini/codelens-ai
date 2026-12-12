"""Unit tests for LLMService fallback/retries, PromptBuilder history, and QueryService."""

import os
from types import SimpleNamespace

import pytest
from google.genai import errors

os.environ.setdefault("GEMINI_API_KEY", "test-key")

from app.core.exceptions import GenerationUnavailableError
from app.generation.llm import LLMService
from app.generation.prompt_builder import PromptBuilder
from app.generation.query_service import QueryService


class _FakeModels:
    def __init__(self, behavior):
        self._behavior = behavior
        self.calls: list[str] = []

    def generate_content(self, model: str, contents: str, config: dict):
        self.calls.append(model)
        result = self._behavior(model, len(self.calls))
        if isinstance(result, Exception):
            raise result
        return SimpleNamespace(text=result)


def test_llm_falls_back_after_primary_timeout():
    def behavior(model: str, _call_num: int):
        if model == "gemini-3.8-flash":
            raise TimeoutError("timed out")
        return "fallback-ok"

    models = _FakeModels(behavior)
    svc = LLMService(
        model="gemini-3.8-flash",
        fallback_model="gemini-3.5-flash-lite",
        client=SimpleNamespace(models=models),
        max_retries=1,
        sleep_fn=lambda _s: None,
    )

    out = svc.generate(system_prompt="sys", user_prompt="usr")
    assert out == "fallback-ok"
    assert models.calls == ["gemini-3.8-flash", "gemini-3.8-flash", "gemini-3.5-flash-lite"]


def test_llm_does_not_retry_or_fallback_on_401():
    def behavior(model: str, _call_num: int):
        raise errors.ClientError(401, {"error": {"message": "bad key"}}, None)

    models = _FakeModels(behavior)
    svc = LLMService(
        model="gemini-3.8-flash",
        fallback_model="gemini-3.5-flash-lite",
        client=SimpleNamespace(models=models),
        max_retries=2,
        sleep_fn=lambda _s: None,
    )

    with pytest.raises(GenerationUnavailableError):
        svc.generate(system_prompt="sys", user_prompt="usr")
    assert models.calls == ["gemini-3.8-flash"]


def test_prompt_builder_includes_recent_history():
    pb = PromptBuilder()
    built = pb.build(
        query="What about Go?",
        context="[SOURCE 1]\nrate_limiter.go",
        history=[{"question": "How does auth work?", "answer": "JWT in jwt_handler.py"}],
    )
    assert "<conversation_history>" in built["user"]
    assert "How does auth work?" in built["user"]
    assert "What about Go?" in built["user"]


def test_query_service_handles_insufficient_evidence_without_llm():
    class _FakePipeline:
        def run(self, query: str):
            return {"sufficient": False, "context": "", "results": []}

    class _FailLLM:
        def generate(self, **_kwargs):
            raise AssertionError("LLM should not be called when evidence is insufficient")

    svc = QueryService(_FakePipeline(), PromptBuilder(), _FailLLM())
    res = svc.answer("How to bake cookies?")
    assert res["sufficient"] is False
    assert res["results"] == []
