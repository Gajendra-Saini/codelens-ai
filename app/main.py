from contextlib import asynccontextmanager
import logging
import time
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from google.genai import types
from qdrant_client import QdrantClient

from app.api.routes import router
from app.core.config import settings
from app.generation.llm import LLMService


logger = logging.getLogger(__name__)
STARTUP_CHECK_TIMEOUT_MS = 5_000


def is_placeholder_api_key(api_key: str | None) -> bool:
    if not api_key or not api_key.strip():
        return True
    normalized = api_key.strip().lower()
    return normalized.startswith("your_") or "placeholder" in normalized


def validate_gemini_startup(
    api_key: str | None = None,
    model_name: str | None = None,
    client=None,
) -> None:
    key = settings.gemini_api_key if api_key is None else api_key
    configured_model = model_name or settings.gemini_model

    if is_placeholder_api_key(key):
        logger.warning(
            "GEMINI_API_KEY is missing or a placeholder; "
            "skipping Gemini model validation at startup."
        )
        return

    try:
        check_client = client or genai.Client(
            api_key=key,
            http_options=types.HttpOptions(
                timeout=STARTUP_CHECK_TIMEOUT_MS,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        target = configured_model.removeprefix("models/")
        available = {
            getattr(m, "name", "").removeprefix("models/")
            for m in check_client.models.list()
            if getattr(m, "name", None)
        }
        if target not in available:
            logger.warning(
                "Configured GEMINI_MODEL '%s' was not found in Gemini models list.",
                configured_model,
            )
    except Exception as exc:
        logger.warning(
            "Could not validate GEMINI_MODEL '%s' at startup: %s",
            configured_model,
            type(exc).__name__,
        )


@asynccontextmanager
async def lifespan(app: FastAPI):

    # Keep startup lightweight.
    # Heavy ML services are initialized lazily when needed.

    validate_gemini_startup()

    app.state.llm_service = LLMService()

    app.state.repository_indexing_service = None
    app.state.retrieval_service = None

    if settings.preload_models:
        from app.embeddings.service import EmbeddingService
        from app.retrieval.service import RetrievalService

        embedding_service = EmbeddingService()
        app.state.embedding_service = embedding_service
        app.state.retrieval_service = RetrievalService(
            embedding_service=embedding_service
        )

    yield

    # Application shutdown
    # Cleanup can be added here later.


app = FastAPI(
    title="CodeLens AI",
    lifespan=lifespan,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or uuid4().hex[:12]
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "http request_id=%s method=%s path=%s status=%s duration_ms=%.2f",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


@app.get("/")
def root():
    return {
        "message": "CodeLens AI is running"
    }


@app.get("/health")
def health():
    return {
        "status": "ok"
    }


@app.get("/ready")
def ready():
    try:
        client = QdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key,
            timeout=3,
        )
        client.get_collections()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Qdrant unavailable: {type(exc).__name__}",
        ) from exc

    key_set = not is_placeholder_api_key(settings.gemini_api_key)
    model_loaded = getattr(app.state, "embedding_service", None) is not None
    return {
        "status": "ready",
        "qdrant": "ok",
        "model_loaded": model_loaded,
        "api_key_set": key_set,
    }


app.include_router(router)
