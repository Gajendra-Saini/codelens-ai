import logging
from types import SimpleNamespace

from app.main import validate_gemini_startup


class FakeModels:
    def __init__(self, names=None, exc=None):
        self._names = names or []
        self._exc = exc
        self.called = False

    def list(self):
        self.called = True
        if self._exc is not None:
            raise self._exc
        return [SimpleNamespace(name=n) for n in self._names]


class FakeClient:
    def __init__(self, names=None, exc=None):
        self.models = FakeModels(names=names, exc=exc)


def test_startup_warns_and_skips_list_for_placeholder_key(caplog):
    client = FakeClient(names=["models/gemini-3.8-flash"])

    with caplog.at_level(logging.WARNING):
        validate_gemini_startup(
            api_key="your_gemini_api_key_here",
            model_name="gemini-3.8-flash",
            client=client,
        )

    assert not client.models.called
    assert "placeholder" in caplog.text.lower()


def test_startup_warns_when_model_not_found(caplog):
    client = FakeClient(names=["models/gemini-2.5-flash"])

    with caplog.at_level(logging.WARNING):
        validate_gemini_startup(
            api_key="real-looking-key",
            model_name="gemini-3.8-flash",
            client=client,
        )

    assert client.models.called
    assert "not found" in caplog.text.lower()


def test_startup_handles_models_prefix_without_warning(caplog):
    client = FakeClient(names=["models/gemini-3.8-flash"])

    with caplog.at_level(logging.WARNING):
        validate_gemini_startup(
            api_key="real-looking-key",
            model_name="gemini-3.8-flash",
            client=client,
        )

    assert client.models.called
    assert caplog.records == []


def test_startup_never_crashes_when_models_list_fails(caplog):
    client = FakeClient(exc=TimeoutError("timed out"))

    with caplog.at_level(logging.WARNING):
        validate_gemini_startup(
            api_key="real-looking-key",
            model_name="gemini-3.8-flash",
            client=client,
        )

    assert client.models.called
    assert "could not validate" in caplog.text.lower()
