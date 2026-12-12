"""Unit tests for repository URL normalization and file filtering."""

import os
from pathlib import Path

from uuid import uuid4

os.environ.setdefault("GEMINI_API_KEY", "test-key")

from app.repositories.loader import RepositoryLoader
from app.repositories.models import Repository


def test_normalize_repo_url_and_deterministic_id(tmp_path: Path):
    loader = RepositoryLoader(storage_dir=tmp_path)

    url_a = "https://github.com/Gajendra-Saini/testingcodelens"
    url_b = "https://GITHUB.COM/Gajendra-Saini/testingcodelens.git/"

    assert loader._normalize_repo_url(url_a) == loader._normalize_repo_url(url_b)
    assert loader._get_repository_id(url_a) == loader._get_repository_id(url_b)


def test_loader_skips_secrets_and_lockfiles(tmp_path: Path):
    repo_dir = tmp_path / "sample_repo"
    repo_dir.mkdir()
    (repo_dir / ".env").write_text("SECRET=123", encoding="utf-8")
    (repo_dir / "private.pem").write_text("KEY", encoding="utf-8")
    (repo_dir / "package-lock.json").write_text("{}", encoding="utf-8")
    (repo_dir / "main.py").write_text("def hello():\n    return 'world'\n", encoding="utf-8")

    loader = RepositoryLoader(storage_dir=tmp_path)
    repo = Repository(id=uuid4(), url="https://github.com/example/sample_repo", path=repo_dir)
    files = loader.discover_files(repo)
    paths = [f.name for f in files]

    assert "main.py" in paths
    assert ".env" not in paths
    assert "private.pem" not in paths
    assert "package-lock.json" not in paths


def test_index_uploaded_files_sanitizes_paths(tmp_path: Path):
    import pytest
    from app.core.exceptions import InvalidRepositoryUrlError
    from app.indexing.repository_indexer_service import RepositoryIndexingService

    class _FakeIndexer:
        def __init__(self):
            self.indexed: list[str] = []

        def index_file(self, repository_id: str, code_file):
            self.indexed.append(str(code_file.path))
            return {"status": "indexed", "path": str(code_file.path)}

        def remove_deleted_files(self, repository_id: str, current_file_paths):
            return []

    loader = RepositoryLoader(storage_dir=tmp_path)
    fake_indexer = _FakeIndexer()
    svc = RepositoryIndexingService(repository_loader=loader, repository_indexer=fake_indexer)

    res = svc.index_uploaded_files(
        "My Project",
        [("../../etc/passwd.py", "x = 1\n"), ("src/app.py", "def run():\n    return 1\n")],
    )
    assert res["files_found"] == 2
    assert "src/app.py" in fake_indexer.indexed
    assert "etc/passwd.py" in fake_indexer.indexed

    with pytest.raises(InvalidRepositoryUrlError):
        svc.index_uploaded_files("empty", [])
