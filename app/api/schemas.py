from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, StringConstraints, model_validator

from app.core.config import settings


class RepositoryIndexRequest(BaseModel):
    repo_url: str


class UploadedFileItem(BaseModel):
    path: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=500),
    ]
    content: str


class RepositoryUploadRequest(BaseModel):
    project_name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=120),
    ] = "uploaded-project"
    files: list[UploadedFileItem]

    @model_validator(mode="after")
    def validate_upload_limits(self) -> "RepositoryUploadRequest":
        if len(self.files) > settings.max_upload_files:
            raise ValueError(
                f"Too many files uploaded ({len(self.files)}). "
                f"Maximum allowed is {settings.max_upload_files}."
            )
        total_bytes = sum(len(f.content.encode("utf-8")) for f in self.files)
        if total_bytes > settings.max_upload_total_bytes:
            raise ValueError(
                f"Total upload size ({total_bytes} bytes) exceeds "
                f"limit of {settings.max_upload_total_bytes} bytes."
            )
        return self


class HistoryTurn(BaseModel):
    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=1000),
    ]
    answer: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=4000),
    ]


class QueryRequest(BaseModel):
    repository_id: UUID
    question: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=1000,
        ),
    ]
    history: list[HistoryTurn] = []
