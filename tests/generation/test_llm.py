import pytest
from google.genai import errors

from app.core.exceptions import GenerationUnavailableError
from app.generation.llm import LLMService


class FakeResponse:

    text = "This is a generated answer."


class FakeModels:

    def __init__(self, side_effects=None):
        self.last_call = None
        self.calls = 0
        self._side_effects = list(side_effects or [])

    def generate_content(
        self,
        model,
        contents,
        config,
    ):
        self.calls += 1
        self.last_call = {
            "model": model,
            "contents": contents,
            "config": config,
        }

        if self._side_effects:
            effect = self._side_effects.pop(0)
            if isinstance(effect, Exception):
                raise effect
            return effect

        return FakeResponse()


class FakeClient:

    def __init__(self, side_effects=None):
        self.models = FakeModels(side_effects=side_effects)


def test_llm_service_generates_answer():
    client = FakeClient()
    service = LLMService(model="test-model", client=client)

    result = service.generate(
        system_prompt="You are a code assistant.",
        user_prompt="Explain this code.",
    )

    assert result == "This is a generated answer."
    assert client.models.last_call["model"] == "test-model"
    assert client.models.last_call["contents"] == "Explain this code."
    assert (
        client.models.last_call["config"]["system_instruction"]
        == "You are a code assistant."
    )


def test_llm_retries_twice_then_succeeds():
    sleep_delays = []
    client = FakeClient(
        side_effects=[
            errors.ServerError(503, {"error": {"message": "busy"}}),
            errors.ServerError(500, {"error": {"message": "oops"}}),
            FakeResponse(),
        ]
    )
    service = LLMService(
        model="test-model",
        client=client,
        sleep_fn=sleep_delays.append,
    )

    result = service.generate("sys", "user")

    assert result == "This is a generated answer."
    assert client.models.calls == 3
    assert len(sleep_delays) == 2
    assert 1.0 <= sleep_delays[0] <= 1.5
    assert 2.0 <= sleep_delays[1] <= 2.5


def test_llm_always_failing_calls_exactly_4_times():
    sleep_delays = []
    client = FakeClient(
        side_effects=[
            errors.ClientError(429, {"error": {"message": "rate limit"}})
            for _ in range(4)
        ]
    )
    service = LLMService(
        model="test-model",
        client=client,
        sleep_fn=sleep_delays.append,
    )

    with pytest.raises(GenerationUnavailableError) as exc_info:
        service.generate("sys", "user")

    assert client.models.calls == 4
    assert len(sleep_delays) == 3
    assert 1.0 <= sleep_delays[0] <= 1.5
    assert 2.0 <= sleep_delays[1] <= 2.5
    assert 4.0 <= sleep_delays[2] <= 4.5
    assert "429" in str(exc_info.value)


def test_llm_retries_on_timeout():
    sleep_delays = []
    client = FakeClient(
        side_effects=[TimeoutError("timed out") for _ in range(4)]
    )
    service = LLMService(
        model="test-model",
        client=client,
        sleep_fn=sleep_delays.append,
    )

    with pytest.raises(GenerationUnavailableError):
        service.generate("sys", "user")

    assert client.models.calls == 4
    assert len(sleep_delays) == 3


@pytest.mark.parametrize("status_code", [400, 401, 403])
def test_llm_does_not_retry_on_client_errors(status_code):
    sleep_delays = []
    client = FakeClient(
        side_effects=[
            errors.ClientError(status_code, {"error": {"message": "bad"}})
        ]
    )
    service = LLMService(
        model="test-model",
        client=client,
        sleep_fn=sleep_delays.append,
    )

    with pytest.raises(GenerationUnavailableError) as exc_info:
        service.generate("sys", "user")

    assert client.models.calls == 1
    assert sleep_delays == []
    assert str(status_code) in str(exc_info.value)
