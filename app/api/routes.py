from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)

from app.api.dependencies import (
    get_query_service,
    get_repository_indexing_service,
    get_retrieval_service,
)
from app.api.rate_limit import enforce_rate_limit

from app.api.schemas import (
    QueryRequest,
    RepositoryIndexRequest,
    RepositoryUploadRequest,
)

from app.core.exceptions import (
    GenerationUnavailableError,
    InvalidRepositoryUrlError,
    RepositoryCloneError,
    RepositoryIndexingInProgressError,
    RepositoryNotFoundError,
)

from app.generation.query_service import (
    QueryService,
)

from app.indexing.repository_indexer_service import (
    RepositoryIndexingService,
)


router = APIRouter()


@router.post("/repositories/index", dependencies=[Depends(enforce_rate_limit)])
def index_repository(
    request: RepositoryIndexRequest,
    service: RepositoryIndexingService = Depends(
        get_repository_indexing_service
    ),
    retrieval_service=Depends(
        get_retrieval_service
    ),
):
    try:
        result = service.index_repository(
            request.repo_url
        )

        retrieval_service.invalidate_repository(
            result["repository_id"]
        )

        return result

    except InvalidRepositoryUrlError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except RepositoryCloneError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except RepositoryIndexingInProgressError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post("/repositories/upload", dependencies=[Depends(enforce_rate_limit)])
def upload_repository(
    request: RepositoryUploadRequest,
    service: RepositoryIndexingService = Depends(
        get_repository_indexing_service
    ),
    retrieval_service=Depends(
        get_retrieval_service
    ),
):
    try:
        result = service.index_uploaded_files(
            project_name=request.project_name,
            files=[(f.path, f.content) for f in request.files],
        )
        retrieval_service.invalidate_repository(result["repository_id"])
        return result
    except InvalidRepositoryUrlError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("/query", dependencies=[Depends(enforce_rate_limit)])
def query_repository(
    request: QueryRequest,
    query_service: QueryService = Depends(
        get_query_service
    ),
):
    try:
        history = [
            {"question": turn.question, "answer": turn.answer}
            for turn in request.history[-3:]
        ]
        return query_service.answer(
            request.question,
            history=history or None,
        )

    except RepositoryNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except GenerationUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc