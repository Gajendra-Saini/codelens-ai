# This file handles the indexing of an entire repository.
# It connects the loader, chunker, embedding, metadata, and Qdrant services.


import re
import threading
from pathlib import Path
from uuid import UUID, uuid4

from app.core.exceptions import InvalidRepositoryUrlError, RepositoryIndexingInProgressError
from app.embeddings.service import EmbeddingService
from app.indexing.indexer import Indexer
from app.indexing.metadata import IndexMetadataStore
from app.indexing.repository_indexer import RepositoryIndexer
from app.repositories.loader import RepositoryLoader
from app.repositories.models import Repository
from app.repositories.chunker_router import ChunkerRouter
from app.vectorstore.qdrant import QdrantVectorStore


class RepositoryIndexingService:

    def __init__(
        self,
        repository_loader=None,
        repository_indexer=None,
        embedding_service=None,
    ):
        # Repository loader
        self.repository_loader = (
            repository_loader
            or RepositoryLoader(
                storage_dir="storage/repositories"
            )
        )

        self._locks_guard = threading.Lock()
        self._repo_locks: dict[str, threading.Lock] = {}

        # Allow dependency injection for testing later
        if repository_indexer is not None:
            self.repository_indexer = repository_indexer
            return

        # Metadata
        metadata_store = IndexMetadataStore(
            metadata_path="storage/index_metadata.json"
        )

        # Incremental indexing logic
        indexer = Indexer(
            metadata_store=metadata_store
        )

        # Code-aware chunking router
        chunker = ChunkerRouter()

        # Embeddings
        embedding_service = (
            embedding_service
            or EmbeddingService()
        )

        # Qdrant
        vector_store = QdrantVectorStore(
            collection_name="codelens_chunks"
        )

        # File-level indexing pipeline
        self.repository_indexer = RepositoryIndexer(
            indexer=indexer,
            chunker=chunker,
            embedding_service=embedding_service,
            vector_store=vector_store,
        )

    def _resolve_lock_key(self, repo_url: str) -> str:
        get_id = getattr(
            self.repository_loader,
            "_get_repository_id",
            None,
        )
        if callable(get_id):
            candidate = get_id(repo_url)
            if isinstance(candidate, (UUID, str)):
                return str(candidate)

        return repo_url.strip().rstrip("/").lower()

    def _get_repo_lock(self, lock_key: str) -> threading.Lock:
        with self._locks_guard:
            lock = self._repo_locks.get(lock_key)
            if lock is None:
                lock = threading.Lock()
                self._repo_locks[lock_key] = lock
            return lock

    def _index_loaded_repository(self, repository: Repository):
        # Discover supported files
        file_paths = self.repository_loader.discover_files(repository)

        # Convert paths -> CodeFile objects
        code_files = self.repository_loader.build_code_files(
            repository,
            file_paths,
        )

        # Keep track of files currently present
        current_file_paths = set()
        results = []

        # Index each file
        for code_file in code_files:
            file_path = str(code_file.path)
            current_file_paths.add(file_path)
            result = self.repository_indexer.index_file(
                repository_id=str(repository.id),
                code_file=code_file,
            )
            results.append(result)

        # Remove files that disappeared from repository
        deleted_files = self.repository_indexer.remove_deleted_files(
            repository_id=str(repository.id),
            current_file_paths=current_file_paths,
        )

        return {
            "repository_id": str(repository.id),
            "files_found": len(code_files),
            "results": results,
            "deleted_files": list(deleted_files),
        }

    def index_repository(self, repo_url: str):

        lock_key = self._resolve_lock_key(repo_url)
        lock = self._get_repo_lock(lock_key)

        if not lock.acquire(blocking=False):
            raise RepositoryIndexingInProgressError(
                "Repository indexing is already in progress."
            )

        try:
            # 1. Clone or update repository
            repository = self.repository_loader.clone(repo_url)
            return self._index_loaded_repository(repository)
        finally:
            lock.release()

    def index_uploaded_files(
        self,
        project_name: str,
        files: list[tuple[str, str]],
    ):
        if not files:
            raise InvalidRepositoryUrlError("Please upload at least one file.")

        repo_id = uuid4()
        storage_root = Path(self.repository_loader.storage_dir)
        dest_dir = (storage_root / str(repo_id)).resolve()
        dest_dir.mkdir(parents=True, exist_ok=True)

        written = 0
        for raw_path, content in files:
            clean_rel = raw_path.replace("\\", "/").lstrip("/")
            parts = [p for p in clean_rel.split("/") if p and p not in (".", "..")]
            if not parts:
                continue
            target = (dest_dir / Path(*parts)).resolve()
            if not str(target).startswith(str(dest_dir)):
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            written += 1

        if written == 0:
            raise InvalidRepositoryUrlError("No valid files found in upload.")

        safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "-", project_name).strip("-") or "uploaded-project"
        repository = Repository(
            id=repo_id,
            url=f"upload://{safe_name}",
            path=dest_dir,
        )
        return self._index_loaded_repository(repository)