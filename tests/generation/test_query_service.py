class FakeRetrievalPipeline:

    def run(self, query):
        return {
            "sufficient": True,
            "context": "File: auth.txt\nvalidate_token() handles authentication.",
            "results": [
                {
                    "id": ("auth.txt", 0),
                    "score": 0.95,
                    "chunk": "validate_token() handles authentication.",
                }
            ],
        }


class FakePromptBuilder:

    def build(self, query, context):
        return {
            "system": "You are CodeLens AI.",
            "user": f"{context}\nQuestion: {query}",
        }


class FakeLLMService:

    def generate(self, system_prompt, user_prompt):
        return "Authentication is handled by validate_token()."


def test_query_service_generates_answer():

    from app.generation.query_service import QueryService

    service = QueryService(
        retrieval_pipeline=FakeRetrievalPipeline(),
        prompt_builder=FakePromptBuilder(),
        llm_service=FakeLLMService(),
    )

    result = service.answer(
        "Where is authentication handled?"
    )

    assert result["sufficient"] is True

    assert (
        result["answer"]
        == "Authentication is handled by validate_token()."
    )

    assert len(result["results"]) == 1

class EmptyRetrievalPipeline:

    def run(self, query):
        return {
            "sufficient": False,
            "context": None,
            "results": [],
        }


class FailingLLMService:

    def generate(self, system_prompt, user_prompt):
        raise AssertionError(
            "LLM should not be called when evidence is insufficient"
        )


def test_query_service_stops_when_evidence_is_insufficient():

    from app.generation.query_service import QueryService

    service = QueryService(
        retrieval_pipeline=EmptyRetrievalPipeline(),
        prompt_builder=FakePromptBuilder(),
        llm_service=FailingLLMService(),
    )

    result = service.answer(
        "Where is authentication handled?"
    )

    assert result["sufficient"] is False

    assert (
        result["answer"]
        == "Sufficient evidence was not found in the repository."
    )

    assert result["results"] == []


def test_query_returns_only_sources_included_in_prompt_after_token_budget():
    from pathlib import Path
    from types import SimpleNamespace
    from app.context.builder import ContextBuilder
    from app.generation.prompt_builder import PromptBuilder
    from app.generation.query_service import QueryService
    from app.repositories.models import CodeChunk
    from app.retrieval.pipeline import RetrievalPipeline
    from app.retrieval.relevance import RelevanceGate

    c1 = CodeChunk(
        content="first chunk " * 10,
        path=Path("first.py"),
        language="python",
        structure_type="lines",
        name="first.py",
        parent=None,
        start_line=1,
        end_line=5,
    )
    c2 = CodeChunk(
        content="second chunk " * 40,
        path=Path("second.py"),
        language="python",
        structure_type="lines",
        name="second.py",
        parent=None,
        start_line=1,
        end_line=20,
    )

    fake_retriever = SimpleNamespace(
        retrieve=lambda query, limit=5: [
            {"id": ("first.py", 0), "score": 1.0, "chunk": c1},
            {"id": ("second.py", 0), "score": 0.2, "chunk": c2},
        ]
    )
    pipeline = RetrievalPipeline(
        retriever=fake_retriever,
        relevance_gate=RelevanceGate(threshold=-5.0),
        context_builder=ContextBuilder(max_tokens=70),
    )

    captured = {}

    class CapturingLLM:
        def generate(self, system_prompt, user_prompt):
            captured["user_prompt"] = user_prompt
            return "ok"

    service = QueryService(
        retrieval_pipeline=pipeline,
        prompt_builder=PromptBuilder(),
        llm_service=CapturingLLM(),
    )

    res = service.answer("Explain first.py")
    assert len(res["results"]) == 1
    assert res["results"][0]["id"] == ("first.py", 0)
    assert "File: first.py" in captured["user_prompt"]
    assert "File: second.py" not in captured["user_prompt"]


def test_query_route_validates_question_length_and_strips_whitespace():
    from uuid import uuid4
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes import router

    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    repo_id = str(uuid4())

    for bad_q in ("", "   \n\t  ", "a" * 1001):
        resp = client.post(
            "/query",
            json={"repository_id": repo_id, "question": bad_q},
        )
        assert resp.status_code == 422


def test_query_route_returns_503_on_generation_unavailable():
    from uuid import uuid4
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.dependencies import get_query_service
    from app.api.routes import router
    from app.core.exceptions import GenerationUnavailableError

    class BrokenQueryService:
        def answer(self, question):
            raise GenerationUnavailableError("LLM down")

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_query_service] = lambda: BrokenQueryService()
    client = TestClient(app)

    resp = client.post(
        "/query",
        json={"repository_id": str(uuid4()), "question": "  hello  "},
    )
    assert resp.status_code == 503
    assert resp.json()["detail"] == "LLM down"