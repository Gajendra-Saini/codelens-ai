import logging
import random
import time

from google import genai
from google.genai import errors, types

from app.core.config import settings
from app.core.exceptions import (
    GenerationUnavailableError,
)


logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {429, 500, 503, 504}
NON_RETRYABLE_STATUS_CODES = {400, 401, 403}
BACKOFF_SECONDS = (1.0, 2.0, 4.0)
REQUEST_TIMEOUT_MS = 30_000


class LLMService:

    def __init__(
        self,
        model: str | None = None,
        fallback_model: str | None = None,
        client=None,
        max_retries: int = 3,
        sleep_fn=time.sleep,
    ):
        timeout_ms = getattr(settings, "llm_timeout_ms", REQUEST_TIMEOUT_MS)
        self.client = (
            client
            or genai.Client(
                api_key=settings.gemini_api_key,
                http_options=types.HttpOptions(
                    timeout=timeout_ms,
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            )
        )

        self.model = model or settings.gemini_model
        configured_fallback = getattr(settings, "gemini_fallback_model", None)
        self.fallback_model = (
            fallback_model if fallback_model is not None else configured_fallback
        )
        self.max_retries = max_retries
        self._sleep = sleep_fn

    def _is_retryable(self, exc: Exception) -> bool:
        if isinstance(exc, TimeoutError):
            return True
        if isinstance(exc, errors.APIError):
            return exc.code in RETRYABLE_STATUS_CODES
        return "timeout" in type(exc).__name__.lower()

    def _error_message(self, exc: Exception) -> str:
        if isinstance(exc, errors.APIError):
            if exc.code in (401, 403):
                return (
                    f"Generation request was rejected (status {exc.code}). "
                    "Check your GEMINI_API_KEY configuration."
                )
            if exc.code in NON_RETRYABLE_STATUS_CODES:
                return f"Generation request was rejected (status {exc.code})."
            return (
                f"The generation service is temporarily unavailable "
                f"(status {exc.code})."
            )
        return "The generation service is temporarily unavailable."

    def _generate_with_model(
        self,
        model_name: str,
        system_prompt: str,
        user_prompt: str,
    ):
        for attempt in range(self.max_retries + 1):
            try:
                response = self.client.models.generate_content(
                    model=model_name,
                    contents=user_prompt,
                    config={
                        "system_instruction": system_prompt,
                    },
                )
                return response.text

            except (errors.APIError, TimeoutError) as exc:
                if not self._is_retryable(exc) or attempt >= self.max_retries:
                    raise

                base_delay = BACKOFF_SECONDS[
                    min(attempt, len(BACKOFF_SECONDS) - 1)
                ]
                jitter = random.uniform(0.0, 0.5)
                self._sleep(base_delay + jitter)
            except Exception as exc:
                if (
                    "timeout" in type(exc).__name__.lower()
                    and attempt < self.max_retries
                ):
                    base_delay = BACKOFF_SECONDS[
                        min(attempt, len(BACKOFF_SECONDS) - 1)
                    ]
                    jitter = random.uniform(0.0, 0.5)
                    self._sleep(base_delay + jitter)
                    continue
                raise

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
    ):
        try:
            return self._generate_with_model(
                self.model, system_prompt, user_prompt
            )
        except Exception as exc:
            should_fallback = (
                self.fallback_model
                and self.fallback_model != self.model
                and self._is_retryable(exc)
            )
            if should_fallback:
                logger.warning(
                    "Primary model %s failed (%s); falling back to %s",
                    self.model,
                    type(exc).__name__,
                    self.fallback_model,
                )
                try:
                    return self._generate_with_model(
                        self.fallback_model, system_prompt, user_prompt
                    )
                except Exception as fallback_exc:
                    raise GenerationUnavailableError(
                        self._error_message(fallback_exc)
                    ) from fallback_exc

            raise GenerationUnavailableError(
                self._error_message(exc)
            ) from exc
