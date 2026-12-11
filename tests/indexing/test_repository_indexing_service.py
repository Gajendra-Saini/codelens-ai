from pathlib import Path
from uuid import uuid4
from unittest.mock import Mock

from app.indexing.repository_indexer_service import (
    RepositoryIndexingService,
)
from app.repositories.models import CodeFile, Repository


def create_service():
    repository_loader = Mock()
    repository_indexer = Mock()

    service = RepositoryIndexingService(
        repository_loader=repository_loader,
        repository_indexer=repository_indexer,
    )

    return service, repository_loader, repository_indexer


def create_repository():
    repository_id = uuid4()

    repository = Repository(
        id=repository_id,
        path=Path("/fake/repository"),
    )

    return repository


# ============================================================
# TEST 1
# New repository gets indexed
# ============================================================

def test_new_repository_is_indexed():

    service, repository_loader, repository_indexer = (
        create_service()
    )

    repository = create_repository()

    repository_loader.clone.return_value = repository

    repository_loader.discover_files.return_value = [
        Path("/fake/repository/auth.txt"),
        Path("/fake/repository/database.txt"),
    ]

    code_files = [
        CodeFile(
            repository_id=repository.id,
            path=Path("auth.txt"),
            language="text",
            content="authentication logic",
            size=20,
        ),
        CodeFile(
            repository_id=repository.id,
            path=Path("database.txt"),
            language="text",
            content="database logic",
            size=15,
        ),
    ]

    repository_loader.build_code_files.return_value = code_files

    repository_indexer.index_file.side_effect = [
        {
            "status": "indexed",
            "path": "auth.txt",
            "chunks": 1,
        },
        {
            "status": "indexed",
            "path": "database.txt",
            "chunks": 1,
        },
    ]

    repository_indexer.remove_deleted_files.return_value = set()

    result = service.index_repository(
        "https://github.com/Gajendra-Saini/testingrag"
    )

    assert result["repository_id"] == str(repository.id)

    assert result["files_found"] == 2

    assert len(result["results"]) == 2

    assert result["results"][0]["status"] == "indexed"
    assert result["results"][1]["status"] == "indexed"

    assert result["deleted_files"] == []


# ============================================================
# TEST 2
# Repository loader is called correctly
# ============================================================

def test_repository_is_loaded_with_correct_url():

    service, repository_loader, repository_indexer = (
        create_service()
    )

    repository = create_repository()

    repository_loader.clone.return_value = repository

    repository_loader.discover_files.return_value = []

    repository_loader.build_code_files.return_value = []

    repository_indexer.remove_deleted_files.return_value = set()

    repo_url = "https://github.com/Gajendra-Saini/testingrag"

    service.index_repository(repo_url)

    repository_loader.clone.assert_called_once_with(
        repo_url
    )


# ============================================================
# TEST 3
# Files are discovered from repository
# ============================================================

def test_files_are_discovered_from_repository():

    service, repository_loader, repository_indexer = (
        create_service()
    )

    repository = create_repository()

    repository_loader.clone.return_value = repository

    discovered_files = [
        Path("/fake/repository/auth.txt"),
        Path("/fake/repository/database.txt"),
    ]

    repository_loader.discover_files.return_value = (
        discovered_files
    )

    repository_loader.build_code_files.return_value = []

    repository_indexer.remove_deleted_files.return_value = set()

    service.index_repository(
        "https://github.com/Gajendra-Saini/testingrag"
    )

    repository_loader.discover_files.assert_called_once_with(
        repository
    )


# ============================================================
# TEST 4
# CodeFiles are built correctly
# ============================================================

def test_code_files_are_built_from_discovered_paths():

    service, repository_loader, repository_indexer = (
        create_service()
    )

    repository = create_repository()

    repository_loader.clone.return_value = repository

    discovered_files = [
        Path("/fake/repository/auth.txt"),
        Path("/fake/repository/database.txt"),
    ]

    repository_loader.discover_files.return_value = (
        discovered_files
    )

    repository_loader.build_code_files.return_value = []

    repository_indexer.remove_deleted_files.return_value = set()

    service.index_repository(
        "https://github.com/Gajendra-Saini/testingrag"
    )

    repository_loader.build_code_files.assert_called_once_with(
        repository,
        discovered_files,
    )


# ============================================================
# TEST 5
# Every CodeFile is passed to RepositoryIndexer
# ============================================================

def test_every_code_file_is_indexed():

    service, repository_loader, repository_indexer = (
        create_service()
    )

    repository = create_repository()

    repository_loader.clone.return_value = repository

    repository_loader.discover_files.return_value = []

    code_files = [
        CodeFile(
            repository_id=repository.id,
            path=Path("auth.txt"),
            language="text",
            content="authentication logic",
            size=20,
        ),
        CodeFile(
            repository_id=repository.id,
            path=Path("database.txt"),
            language="text",
            content="database logic",
            size=15,
        ),
    ]

    repository_loader.build_code_files.return_value = (
        code_files
    )

    repository_indexer.index_file.return_value = {
        "status": "indexed",
        "path": "test.txt",
        "chunks": 1,
    }

    repository_indexer.remove_deleted_files.return_value = set()

    service.index_repository(
        "https://github.com/Gajendra-Saini/testingrag"
    )

    assert repository_indexer.index_file.call_count == 2

    repository_indexer.index_file.assert_any_call(
        repository_id=str(repository.id),
        code_file=code_files[0],
    )

    repository_indexer.index_file.assert_any_call(
        repository_id=str(repository.id),
        code_file=code_files[1],
    )


# ============================================================
# TEST 6
# Current file paths are passed to deleted-file cleanup
# ============================================================

def test_current_file_paths_are_passed_to_cleanup():

    service, repository_loader, repository_indexer = (
        create_service()
    )

    repository = create_repository()

    repository_loader.clone.return_value = repository

    repository_loader.discover_files.return_value = []

    code_files = [
        CodeFile(
            repository_id=repository.id,
            path=Path("auth.txt"),
            language="text",
            content="authentication logic",
            size=20,
        ),
        CodeFile(
            repository_id=repository.id,
            path=Path("database.txt"),
            language="text",
            content="database logic",
            size=15,
        ),
    ]

    repository_loader.build_code_files.return_value = (
        code_files
    )

    repository_indexer.remove_deleted_files.return_value = set()

    service.index_repository(
        "https://github.com/Gajendra-Saini/testingrag"
    )

    repository_indexer.remove_deleted_files.assert_called_once_with(
        repository_id=str(repository.id),
        current_file_paths={
            "auth.txt",
            "database.txt",
        },
    )


# ============================================================
# TEST 7
# Deleted files are returned in result
# ============================================================

def test_deleted_files_are_returned():

    service, repository_loader, repository_indexer = (
        create_service()
    )

    repository = create_repository()

    repository_loader.clone.return_value = repository

    repository_loader.discover_files.return_value = []

    repository_loader.build_code_files.return_value = []

    repository_indexer.remove_deleted_files.return_value = {
        "random.txt"
    }

    result = service.index_repository(
        "https://github.com/Gajendra-Saini/testingrag"
    )

    assert result["deleted_files"] == [
        "random.txt"
    ]


# ============================================================
# TEST 8
# Skipped files are still included in results
# ============================================================

def test_skipped_file_is_included_in_results():

    service, repository_loader, repository_indexer = (
        create_service()
    )

    repository = create_repository()

    repository_loader.clone.return_value = repository

    repository_loader.discover_files.return_value = []

    code_file = CodeFile(
        repository_id=repository.id,
        path=Path("auth.txt"),
        language="text",
        content="authentication logic",
        size=20,
    )

    repository_loader.build_code_files.return_value = [
        code_file
    ]

    repository_indexer.index_file.return_value = {
        "status": "skipped",
        "path": "auth.txt",
    }

    repository_indexer.remove_deleted_files.return_value = set()

    result = service.index_repository(
        "https://github.com/Gajendra-Saini/testingrag"
    )

    assert result["results"] == [
        {
            "status": "skipped",
            "path": "auth.txt",
        }
    ]


# ============================================================
# TEST 9
# Empty repository works correctly
# ============================================================

def test_empty_repository():

    service, repository_loader, repository_indexer = (
        create_service()
    )

    repository = create_repository()

    repository_loader.clone.return_value = repository

    repository_loader.discover_files.return_value = []

    repository_loader.build_code_files.return_value = []

    repository_indexer.remove_deleted_files.return_value = set()

    result = service.index_repository(
        "https://github.com/Gajendra-Saini/testingrag"
    )

    assert result["repository_id"] == str(repository.id)

    assert result["files_found"] == 0

    assert result["results"] == []

    assert result["deleted_files"] == []


# ============================================================
# TEST 10
# Multiple files preserve indexing results order
# ============================================================

def test_indexing_results_preserve_file_order():

    service, repository_loader, repository_indexer = (
        create_service()
    )

    repository = create_repository()

    repository_loader.clone.return_value = repository

    repository_loader.discover_files.return_value = []

    code_files = [
        CodeFile(
            repository_id=repository.id,
            path=Path("auth.txt"),
            language="text",
            content="auth",
            size=4,
        ),
        CodeFile(
            repository_id=repository.id,
            path=Path("database.txt"),
            language="text",
            content="database",
            size=8,
        ),
        CodeFile(
            repository_id=repository.id,
            path=Path("payment.txt"),
            language="text",
            content="payment",
            size=7,
        ),
    ]

    repository_loader.build_code_files.return_value = (
        code_files
    )

    repository_indexer.index_file.side_effect = [
        {
            "status": "indexed",
            "path": "auth.txt",
            "chunks": 2,
        },
        {
            "status": "skipped",
            "path": "database.txt",
        },
        {
            "status": "indexed",
            "path": "payment.txt",
            "chunks": 3,
        },
    ]

    repository_indexer.remove_deleted_files.return_value = set()

    result = service.index_repository(
        "https://github.com/Gajendra-Saini/testingrag"
    )

    assert result["results"] == [
        {
            "status": "indexed",
            "path": "auth.txt",
            "chunks": 2,
        },
        {
            "status": "skipped",
            "path": "database.txt",
        },
        {
            "status": "indexed",
            "path": "payment.txt",
            "chunks": 3,
        },
    ]


def test_fixture_repo_with_py_and_md_indexes_end_to_end(tmp_path):
    from unittest.mock import patch
    from app.indexing.indexer import Indexer
    from app.indexing.metadata import IndexMetadataStore
    from app.indexing.repository_indexer import RepositoryIndexer
    from app.repositories.loader import RepositoryLoader
    from app.repositories.text_chunker import TextChunker

    class FakeEmbeddingService:
        model_name = "all-MiniLM-L6-v2"

        def embed_texts(self, texts):
            return [[0.1, 0.2, 0.3] for _ in texts]

    class FakeVectorStore:
        def __init__(self):
            self.points = []

        def delete_file(self, repository_id: str, file_path: str):
            self.points = [
                p
                for p in self.points
                if not (
                    p.payload["repository_id"] == repository_id
                    and p.payload["path"] == file_path
                )
            ]

        def delete_stale_chunks(
            self, repository_id: str, file_path: str, keep_count: int
        ):
            self.points = [
                p
                for p in self.points
                if not (
                    p.payload["repository_id"] == repository_id
                    and p.payload["path"] == file_path
                    and p.payload["chunk_index"] >= keep_count
                )
            ]

        def add_points(self, points):
            self.points.extend(points)

    repo_url = "https://github.com/Gajendra-Saini/fixture-repo"
    loader = RepositoryLoader(storage_dir=tmp_path / "repos")
    repo_id = loader._get_repository_id(repo_url)
    repo_dir = tmp_path / "repos" / str(repo_id)
    (repo_dir / ".git").mkdir(parents=True)
    (repo_dir / "main.py").write_text("def hello():\n    return 'hi'\n", encoding="utf-8")
    (repo_dir / "README.md").write_text("# Fixture\n\nDocs.\n", encoding="utf-8")

    vector_store = FakeVectorStore()
    indexer = Indexer(metadata_store=IndexMetadataStore(metadata_path=tmp_path / "meta.json"))
    repo_indexer = RepositoryIndexer(
        indexer=indexer,
        chunker=TextChunker(),
        embedding_service=FakeEmbeddingService(),
        vector_store=vector_store,
    )
    service = RepositoryIndexingService(
        repository_loader=loader,
        repository_indexer=repo_indexer,
    )

    with patch("app.repositories.loader.subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        result = service.index_repository(repo_url)

    assert result["files_found"] == 2
    assert len(vector_store.points) == 2

    payloads_by_path = {p.payload["path"]: p.payload for p in vector_store.points}
    assert payloads_by_path["main.py"]["language"] == "python"
    assert payloads_by_path["main.py"]["start_line"] == 1
    assert payloads_by_path["main.py"]["end_line"] == 2
    assert payloads_by_path["main.py"]["repository_id"] == str(repo_id)
    assert payloads_by_path["README.md"]["language"] == "markdown"


def test_concurrent_same_repo_returns_409_and_releases_lock_on_error():
    import threading
    from unittest.mock import MagicMock
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.dependencies import (
        get_repository_indexing_service,
        get_retrieval_service,
    )
    from app.api.routes import router

    entered_clone = threading.Event()
    release_clone = threading.Event()

    loader = MagicMock()
    indexer = MagicMock()
    service = RepositoryIndexingService(
        repository_loader=loader,
        repository_indexer=indexer,
    )

    def blocking_clone(repo_url):
        entered_clone.set()
        release_clone.wait(timeout=5)
        raise RuntimeError("boom during clone")

    loader.clone.side_effect = blocking_clone

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_repository_indexing_service] = lambda: service
    app.dependency_overrides[get_retrieval_service] = lambda: MagicMock()

    client = TestClient(app, raise_server_exceptions=False)
    repo_url = "https://github.com/Gajendra-Saini/testingrag"

    first_response = {}

    def run_first():
        first_response["resp"] = client.post(
            "/repositories/index",
            json={"repo_url": repo_url},
        )

    t1 = threading.Thread(target=run_first)
    t1.start()

    assert entered_clone.wait(timeout=5)

    second_resp = client.post(
        "/repositories/index",
        json={"repo_url": repo_url},
    )
    assert second_resp.status_code == 409
    assert "already in progress" in second_resp.json()["detail"].lower()

    release_clone.set()
    t1.join(timeout=5)
    assert first_response["resp"].status_code == 500

    # Lock must be released after failure so a new request can run
    loader.clone.side_effect = None
    loader.clone.return_value = create_repository()
    loader.discover_files.return_value = []
    loader.build_code_files.return_value = []
    indexer.remove_deleted_files.return_value = set()

    third_resp = client.post(
        "/repositories/index",
        json={"repo_url": repo_url},
    )
    assert third_resp.status_code == 200


def test_different_repositories_do_not_block_each_other():
    import threading
    from unittest.mock import MagicMock

    loader = MagicMock()
    indexer = MagicMock()
    service = RepositoryIndexingService(
        repository_loader=loader,
        repository_indexer=indexer,
    )

    both_entered = threading.Barrier(2, timeout=5)

    def parallel_clone(repo_url):
        both_entered.wait()
        return create_repository()

    loader.clone.side_effect = parallel_clone
    loader.discover_files.return_value = []
    loader.build_code_files.return_value = []
    indexer.remove_deleted_files.return_value = set()

    results = []

    def run_index(url):
        results.append(service.index_repository(url))

    t1 = threading.Thread(
        target=run_index,
        args=("https://github.com/Gajendra-Saini/repo-one",),
    )
    t2 = threading.Thread(
        target=run_index,
        args=("https://github.com/Gajendra-Saini/repo-two",),
    )
    t1.start()
    t2.start()
    t1.join(timeout=5)
    t2.join(timeout=5)

    assert len(results) == 2