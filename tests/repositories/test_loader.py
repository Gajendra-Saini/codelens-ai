import pytest

from pathlib import Path
from unittest.mock import patch

from app.core.exceptions import (
    InvalidRepositoryUrlError,
    RepositoryCloneError,
)

from app.repositories.models import Repository

from app.repositories.loader import RepositoryLoader


def test_same_repository_gets_same_id(tmp_path):

    loader = RepositoryLoader(
        storage_dir=tmp_path
    )

    url = "https://github.com/Gajendra-Saini/testingrag"

    id1 = loader._get_repository_id(url)
    id2 = loader._get_repository_id(url)

    assert id1 == id2


def test_different_repositories_get_different_ids(tmp_path):

    loader = RepositoryLoader(
        storage_dir=tmp_path
    )

    url1 = "https://github.com/Gajendra-Saini/testingrag"
    url2 = "https://github.com/Gajendra-Saini/another-repo"

    id1 = loader._get_repository_id(url1)
    id2 = loader._get_repository_id(url2)

    assert id1 != id2


def test_repository_url_normalization(tmp_path):

    loader = RepositoryLoader(
        storage_dir=tmp_path
    )

    url1 = "https://github.com/Gajendra-Saini/testingrag"
    url2 = "https://github.com/Gajendra-Saini/testingrag/"
    url3 = "https://github.com/Gajendra-Saini/testingrag.git"

    id1 = loader._get_repository_id(url1)
    id2 = loader._get_repository_id(url2)
    id3 = loader._get_repository_id(url3)

    assert id1 == id2
    assert id1 == id3


def test_invalid_repository_url_raises_error(tmp_path):

    loader = RepositoryLoader(
        storage_dir=tmp_path
    )

    invalid_url = "https://github.com/Gajendra-Saini"

    with pytest.raises(
        InvalidRepositoryUrlError
    ):
        loader.clone(invalid_url)


def test_clone_calls_git_clone(tmp_path):

    loader = RepositoryLoader(
        storage_dir=tmp_path
    )

    repo_url = "https://github.com/Gajendra-Saini/testingrag"

    with patch(
        "app.repositories.loader.subprocess.run"
    ) as mock_run:

        mock_run.return_value.returncode = 0

        repository = loader.clone(repo_url)

    mock_run.assert_called_once()
    call_args, call_kwargs = mock_run.call_args
    assert call_args[0] == [
        "git",
        "clone",
        "--depth",
        "1",
        repo_url,
        str(repository.path),
    ]
    assert call_kwargs["capture_output"] is True
    assert call_kwargs["text"] is True
    assert call_kwargs["timeout"] == 120
    assert call_kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"

    assert (
        repository.id
        == loader._get_repository_id(repo_url)
    )


def test_existing_repository_uses_git_pull(tmp_path):

    loader = RepositoryLoader(
        storage_dir=tmp_path
    )

    repo_url = "https://github.com/Gajendra-Saini/testingrag"

    repository_id = loader._get_repository_id(
        repo_url
    )

    repository_path = (
        tmp_path / str(repository_id)
    )

    repository_path.mkdir()

    # Make the directory look like
    # an existing Git repository
    (
        repository_path / ".git"
    ).mkdir()

    with patch(
        "app.repositories.loader.subprocess.run"
    ) as mock_run:

        mock_run.return_value.returncode = 0

        repository = loader.clone(repo_url)

    mock_run.assert_called_once()
    call_args, call_kwargs = mock_run.call_args
    assert call_args[0] == [
        "git",
        "-C",
        str(repository_path),
        "pull",
        "--ff-only",
    ]
    assert call_kwargs["capture_output"] is True
    assert call_kwargs["text"] is True
    assert call_kwargs["timeout"] == 60
    assert call_kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"

    assert repository.id == repository_id
    assert repository.path == repository_path


def test_existing_non_git_directory_raises_error(
    tmp_path,
):

    loader = RepositoryLoader(
        storage_dir=tmp_path
    )

    repo_url = "https://github.com/Gajendra-Saini/testingrag"

    repository_id = loader._get_repository_id(
        repo_url
    )

    repository_path = (
        tmp_path / str(repository_id)
    )

    # Directory exists, but there is no .git directory
    repository_path.mkdir()

    with pytest.raises(
        RepositoryCloneError,
        match="not a Git repository",
    ):
        loader.clone(repo_url)


def test_discover_files_recursively(tmp_path):

    loader = RepositoryLoader(
        storage_dir=tmp_path
    )

    repository_path = tmp_path / "repo"

    (repository_path / "docs").mkdir(
        parents=True
    )

    (repository_path / "src").mkdir(
        parents=True
    )

    (
        repository_path / "auth.txt"
    ).write_text(
        "authentication",
        encoding="utf-8",
    )

    (
        repository_path
        / "docs"
        / "database.txt"
    ).write_text(
        "database",
        encoding="utf-8",
    )

    (
        repository_path
        / "src"
        / "payment.txt"
    ).write_text(
        "payment",
        encoding="utf-8",
    )

    (
        repository_path / "README.md"
    ).write_text(
        "readme",
        encoding="utf-8",
    )

    repository = Repository(
        id=loader._get_repository_id(
            "https://github.com/Gajendra-Saini/testingrag"
        ),
        path=repository_path,
    )

    discovered_files = loader.discover_files(
        repository
    )

    discovered_relative_paths = {
        path.relative_to(repository_path)
        for path in discovered_files
    }

    assert discovered_relative_paths == {
        Path("auth.txt"),
        Path("docs/database.txt"),
        Path("src/payment.txt"),
        Path("README.md"),
    }


def test_discover_files_ignores_directories(
    tmp_path,
):

    loader = RepositoryLoader(
        storage_dir=tmp_path
    )

    repository_path = tmp_path / "repo"

    (repository_path / ".git").mkdir(
        parents=True
    )

    (
        repository_path / "__pycache__"
    ).mkdir(parents=True)

    (
        repository_path / ".venv"
    ).mkdir(parents=True)

    (
        repository_path / "node_modules"
    ).mkdir(parents=True)

    (
        repository_path / "docs"
    ).mkdir(parents=True)

    (
        repository_path / "valid.txt"
    ).write_text(
        "valid file",
        encoding="utf-8",
    )

    (
        repository_path
        / ".git"
        / "config.txt"
    ).write_text(
        "should be ignored",
        encoding="utf-8",
    )

    (
        repository_path
        / "__pycache__"
        / "cache.txt"
    ).write_text(
        "should be ignored",
        encoding="utf-8",
    )

    (
        repository_path
        / ".venv"
        / "environment.txt"
    ).write_text(
        "should be ignored",
        encoding="utf-8",
    )

    (
        repository_path
        / "node_modules"
        / "package.txt"
    ).write_text(
        "should be ignored",
        encoding="utf-8",
    )

    (
        repository_path
        / "docs"
        / "guide.txt"
    ).write_text(
        "should be included",
        encoding="utf-8",
    )

    repository = Repository(
        id=loader._get_repository_id(
            "https://github.com/Gajendra-Saini/testingrag"
        ),
        path=repository_path,
    )

    discovered_files = loader.discover_files(
        repository
    )

    discovered_relative_paths = {
        path.relative_to(repository_path)
        for path in discovered_files
    }

    assert discovered_relative_paths == {
        Path("valid.txt"),
        Path("docs/guide.txt"),
    }


def test_discover_files_is_case_insensitive(
    tmp_path,
):

    loader = RepositoryLoader(
        storage_dir=tmp_path
    )

    repository_path = tmp_path / "repo"
    repository_path.mkdir()

    (
        repository_path / "lower.txt"
    ).write_text(
        "lowercase",
        encoding="utf-8",
    )

    (
        repository_path / "upper.TXT"
    ).write_text(
        "uppercase",
        encoding="utf-8",
    )

    repository = Repository(
        id=loader._get_repository_id(
            "https://github.com/Gajendra-Saini/testingrag"
        ),
        path=repository_path,
    )

    discovered_files = loader.discover_files(
        repository
    )

    discovered_names = {
        path.name
        for path in discovered_files
    }

    assert discovered_names == {
        "lower.txt",
        "upper.TXT",
    }


def test_discover_files_ignores_unsupported_extensions(
    tmp_path,
):

    loader = RepositoryLoader(
        storage_dir=tmp_path
    )

    repository_path = tmp_path / "repo"
    repository_path.mkdir()

    (
        repository_path / "valid.txt"
    ).write_text(
        "valid",
        encoding="utf-8",
    )

    (
        repository_path / "script.py"
    ).write_text(
        "print('hello')",
        encoding="utf-8",
    )

    (
        repository_path / "readme.md"
    ).write_text(
        "# README",
        encoding="utf-8",
    )

    (
        repository_path / "data.json"
    ).write_text(
        '{"name": "test"}',
        encoding="utf-8",
    )

    (
        repository_path / "image.png"
    ).write_bytes(b"\x89PNG\r\n")

    (
        repository_path / "app.exe"
    ).write_bytes(b"MZ\x90\x00")

    repository = Repository(
        id=loader._get_repository_id(
            "https://github.com/Gajendra-Saini/testingrag"
        ),
        path=repository_path,
    )

    discovered_files = loader.discover_files(
        repository
    )

    discovered_names = {
        path.name
        for path in discovered_files
    }

    assert discovered_names == {
        "valid.txt",
        "script.py",
        "readme.md",
        "data.json",
    }


def test_build_code_file(tmp_path):

    loader = RepositoryLoader(
        storage_dir=tmp_path
    )

    repository_path = tmp_path / "repo"
    repository_path.mkdir()

    file_path = (
        repository_path / "auth.txt"
    )

    content = (
        "User authentication logic\n"
        "Second line."
    )

    file_path.write_text(
        content,
        encoding="utf-8",
    )

    repository = Repository(
        id=loader._get_repository_id(
            "https://github.com/Gajendra-Saini/testingrag"
        ),
        path=repository_path,
    )

    code_file = loader.build_code_file(
        repository,
        file_path,
    )

    assert code_file.repository_id == repository.id
    assert code_file.path == Path("auth.txt")
    assert code_file.language == "text"
    assert code_file.content == content
    assert code_file.size == file_path.stat().st_size


def test_build_code_file_preserves_nested_relative_path(
    tmp_path,
):

    loader = RepositoryLoader(
        storage_dir=tmp_path
    )

    repository_path = tmp_path / "repo"
    docs_path = repository_path / "docs"

    docs_path.mkdir(parents=True)

    file_path = (
        docs_path / "database.txt"
    )

    file_path.write_text(
        "database documentation",
        encoding="utf-8",
    )

    repository = Repository(
        id=loader._get_repository_id(
            "https://github.com/Gajendra-Saini/testingrag"
        ),
        path=repository_path,
    )

    code_file = loader.build_code_file(
        repository,
        file_path,
    )

    assert code_file.path == Path(
        "docs/database.txt"
    )


def test_build_code_files(tmp_path):

    loader = RepositoryLoader(
        storage_dir=tmp_path
    )

    repository_path = tmp_path / "repo"
    repository_path.mkdir()

    auth_file = (
        repository_path / "auth.txt"
    )

    payment_file = (
        repository_path / "payment.txt"
    )

    auth_file.write_text(
        "authentication logic",
        encoding="utf-8",
    )

    payment_file.write_text(
        "payment logic",
        encoding="utf-8",
    )

    repository = Repository(
        id=loader._get_repository_id(
            "https://github.com/Gajendra-Saini/testingrag"
        ),
        path=repository_path,
    )

    file_paths = [
        auth_file,
        payment_file,
    ]

    code_files = loader.build_code_files(
        repository,
        file_paths,
    )

    assert len(code_files) == 2

    assert code_files[0].path == Path(
        "auth.txt"
    )

    assert (
        code_files[0].content
        == "authentication logic"
    )

    assert code_files[1].path == Path(
        "payment.txt"
    )

    assert (
        code_files[1].content
        == "payment logic"
    )

    assert all(
        code_file.repository_id
        == repository.id
        for code_file in code_files
    )


def test_discover_files_ignores_build_dirs_lock_files_and_huge_files(
    tmp_path,
):
    loader = RepositoryLoader(storage_dir=tmp_path)
    repo_path = tmp_path / "repo"
    repo_path.mkdir()

    (repo_path / "app.py").write_text("print('ok')", encoding="utf-8")
    (repo_path / "package-lock.json").write_text("{}", encoding="utf-8")
    (repo_path / "poetry.lock").write_text("", encoding="utf-8")
    (repo_path / "huge.py").write_text("x" * (200 * 1024 + 1), encoding="utf-8")

    for ignored in ("node_modules", "dist", "build", "storage"):
        d = repo_path / ignored
        d.mkdir()
        (d / "ignored.py").write_text("x = 1", encoding="utf-8")

    repo = Repository(
        id=loader._get_repository_id("https://github.com/Gajendra-Saini/testingrag"),
        path=repo_path,
    )

    discovered = loader.discover_files(repo)

    assert [p.name for p in discovered] == ["app.py"]
    assert loader.skipped_counts["too_large"] == 1
    assert loader.skipped_counts["lock_file"] == 2


def test_build_code_files_skips_invalid_utf8_and_counts(tmp_path):
    loader = RepositoryLoader(storage_dir=tmp_path)
    repo_path = tmp_path / "repo"
    repo_path.mkdir()

    good_file = repo_path / "good.py"
    good_file.write_text("x = 1\n", encoding="utf-8")

    bad_file = repo_path / "bad.py"
    bad_file.write_bytes(b"\xff\xfe\x00\x80")

    repo = Repository(
        id=loader._get_repository_id("https://github.com/Gajendra-Saini/testingrag"),
        path=repo_path,
    )

    code_files = loader.build_code_files(repo, [good_file, bad_file])

    assert len(code_files) == 1
    assert code_files[0].path == Path("good.py")
    assert loader.skipped_counts["invalid_utf8"] == 1


def test_discover_and_chunk_all_real_world_extensions(tmp_path):
    from app.repositories.languages import LANGUAGE_BY_EXTENSION
    from app.repositories.text_chunker import TextChunker

    loader = RepositoryLoader(storage_dir=tmp_path)
    repo_path = tmp_path / "repo"
    repo_path.mkdir()

    for idx, ext in enumerate(LANGUAGE_BY_EXTENSION):
        (repo_path / f"sample_{idx}{ext}").write_text(
            f"line 1 for {ext}\nline 2 for {ext}\n",
            encoding="utf-8",
        )

    repo = Repository(
        id=loader._get_repository_id("https://github.com/Gajendra-Saini/testingrag"),
        path=repo_path,
    )

    discovered = loader.discover_files(repo)
    assert len(discovered) == len(LANGUAGE_BY_EXTENSION)

    code_files = loader.build_code_files(repo, discovered)
    assert len(code_files) == len(LANGUAGE_BY_EXTENSION)

    chunker = TextChunker()
    for code_file in code_files:
        chunks = chunker.create_chunks(code_file)
        assert len(chunks) == 1
        assert chunks[0].language == code_file.language
        assert chunks[0].start_line == 1
        assert chunks[0].end_line == 2


def test_repository_url_case_insensitive_owner_and_repo(tmp_path):
    loader = RepositoryLoader(storage_dir=tmp_path)

    id1 = loader._get_repository_id("https://github.com/User/Repo")
    id2 = loader._get_repository_id("https://github.com/user/repo")

    assert id1 == id2


def test_repository_url_git_suffix_and_trailing_slash_same_id(tmp_path):
    loader = RepositoryLoader(storage_dir=tmp_path)

    id1 = loader._get_repository_id("https://github.com/User/Repo")
    id2 = loader._get_repository_id("https://github.com/User/Repo.git")
    id3 = loader._get_repository_id("https://github.com/User/Repo/")

    assert id1 == id2 == id3


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://github.com/user/repo",
        "https://gitlab.com/user/repo",
        "https://github.com/onlyuser",
        "https://github.com/user/repo/extra",
        "not-a-url",
    ],
)
def test_bad_urls_are_rejected_with_expected_format(tmp_path, bad_url):
    loader = RepositoryLoader(storage_dir=tmp_path)

    with pytest.raises(InvalidRepositoryUrlError) as exc_info:
        loader.clone(bad_url)

    assert "https://github.com/<owner>/<repo>" in str(exc_info.value)


def test_clone_timeout_removes_partial_folder_and_raises(tmp_path):
    import subprocess

    loader = RepositoryLoader(storage_dir=tmp_path)
    repo_url = "https://github.com/Gajendra-Saini/testingrag"
    repo_id = loader._get_repository_id(repo_url)
    dest = tmp_path / str(repo_id)

    def fake_run(*args, **kwargs):
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "partial.txt").write_text("partial", encoding="utf-8")
        raise subprocess.TimeoutExpired(cmd=args[0], timeout=120)

    with patch("app.repositories.loader.subprocess.run", side_effect=fake_run):
        with pytest.raises(RepositoryCloneError) as exc_info:
            loader.clone(repo_url)

    assert "timed out" in str(exc_info.value).lower()
    assert not dest.exists()


def test_pull_timeout_keeps_existing_folder_and_raises(tmp_path):
    import subprocess

    loader = RepositoryLoader(storage_dir=tmp_path)
    repo_url = "https://github.com/Gajendra-Saini/testingrag"
    repo_id = loader._get_repository_id(repo_url)
    dest = tmp_path / str(repo_id)
    (dest / ".git").mkdir(parents=True)

    with patch(
        "app.repositories.loader.subprocess.run",
        side_effect=subprocess.TimeoutExpired(cmd=["git", "pull"], timeout=60),
    ):
        with pytest.raises(RepositoryCloneError) as exc_info:
            loader.clone(repo_url)

    assert "timed out" in str(exc_info.value).lower()
    assert dest.exists()


def test_private_or_missing_repo_returns_clear_error(tmp_path):
    loader = RepositoryLoader(storage_dir=tmp_path)
    repo_url = "https://github.com/Gajendra-Saini/private-repo"

    with patch("app.repositories.loader.subprocess.run") as mock_run:
        mock_run.return_value.returncode = 128
        mock_run.return_value.stderr = (
            "fatal: could not read Username for 'https://github.com': terminal prompts disabled"
        )
        with pytest.raises(RepositoryCloneError) as exc_info:
            loader.clone(repo_url)

    assert str(exc_info.value) == "Repository not found, or it is private."
    assert mock_run.call_args.kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"


def test_oversized_cloned_repo_is_deleted_and_raises(tmp_path):
    loader = RepositoryLoader(storage_dir=tmp_path, max_repo_size_bytes=100)
    repo_url = "https://github.com/Gajendra-Saini/huge-repo"
    repo_id = loader._get_repository_id(repo_url)
    dest = tmp_path / str(repo_id)

    def fake_run(cmd, **kwargs):
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "big.txt").write_text("x" * 200, encoding="utf-8")
        mock_res = type("Result", (), {"returncode": 0, "stderr": ""})()
        return mock_res

    with patch("app.repositories.loader.subprocess.run", side_effect=fake_run):
        with pytest.raises(RepositoryCloneError) as exc_info:
            loader.clone(repo_url)

    assert "maximum allowed size" in str(exc_info.value).lower()
    assert not dest.exists()


def test_discover_files_handles_storage_in_parent_path_and_skips_inner_storage(
    tmp_path,
):
    storage_root = tmp_path / "storage" / "repositories"
    loader = RepositoryLoader(storage_dir=storage_root)
    repo_path = storage_root / "repo-1"
    repo_path.mkdir(parents=True)

    (repo_path / "main.py").write_text("print('ok')\n", encoding="utf-8")

    for inner_ignored in ("storage", "node_modules"):
        d = repo_path / inner_ignored
        d.mkdir()
        (d / "skip.py").write_text("x = 1\n", encoding="utf-8")

    repo = Repository(
        id=loader._get_repository_id("https://github.com/Gajendra-Saini/testingrag"),
        path=repo_path,
    )

    discovered = loader.discover_files(repo)
    assert [p.relative_to(repo_path) for p in discovered] == [Path("main.py")]


def test_discover_files_skips_secret_files(tmp_path):
    loader = RepositoryLoader(storage_dir=tmp_path)
    repo_path = tmp_path / "repo"
    repo_path.mkdir()

    (repo_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    (repo_path / "config.yaml").write_text("port: 8000\n", encoding="utf-8")

    for secret in (
        ".env",
        ".env.local",
        ".env.yaml",
        "server.pem",
        "private.key",
        "id_rsa",
        "id_rsa.pub",
        "cert.p12",
    ):
        (repo_path / secret).write_text("SECRET=123\n", encoding="utf-8")

    repo = Repository(
        id=loader._get_repository_id("https://github.com/Gajendra-Saini/testingrag"),
        path=repo_path,
    )

    discovered_names = {p.name for p in loader.discover_files(repo)}
    assert discovered_names == {"app.py", "config.yaml"}


def test_loader_skips_minified_generated_vendor_and_large_json(tmp_path):
    loader = RepositoryLoader(storage_dir=tmp_path)
    repo_path = tmp_path / "repo"
    repo_path.mkdir()

    (repo_path / "keep.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    (repo_path / "app.min.js").write_text("var a=1;", encoding="utf-8")
    (repo_path / "app.min.css").write_text("body{}", encoding="utf-8")
    (repo_path / "app.js.map").write_text("{}", encoding="utf-8")
    (repo_path / "app.test.tsx.snap").write_text("snap", encoding="utf-8")
    (repo_path / "big.json").write_text('{"x": "' + "a" * (55 * 1024) + '"}', encoding="utf-8")
    (repo_path / "gen.py").write_text("# DO NOT EDIT - auto-generated\nx = 1\n", encoding="utf-8")

    for d in ("vendor", "third_party", "Pods", "target", "bin", "obj"):
        sub = repo_path / d
        sub.mkdir()
        (sub / "lib.py").write_text("x = 1\n", encoding="utf-8")

    repo = Repository(
        id=loader._get_repository_id("https://github.com/Gajendra-Saini/testingrag"),
        path=repo_path,
    )

    discovered = loader.discover_files(repo)
    assert {p.name for p in discovered} == {"keep.py", "gen.py"}

    code_files = loader.build_code_files(repo, discovered)
    assert [str(cf.path) for cf in code_files] == ["keep.py"]
    assert loader.skipped_counts["generated"] == 1