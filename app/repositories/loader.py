import os
from pathlib import Path
import subprocess
import shutil
from urllib.parse import urlparse, urlunparse
from uuid import UUID, uuid5

from app.core.config import settings
from app.repositories.models import CodeFile, Repository
from app.repositories.validator import validate_git_url
from app.repositories.languages import LANGUAGE_BY_EXTENSION
from app.core.exceptions import (
    InvalidRepositoryUrlError,
    RepositoryCloneError,
)


IGNORED_DIRECTORIES = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    "storage",
    ".pytest_cache",
    "vendor",
    "third_party",
    "Pods",
    "target",
    "bin",
    "obj",
}

MAX_FILE_SIZE_BYTES = 200 * 1024
MAX_JSON_SIZE_BYTES = 50 * 1024

LOCK_FILE_NAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "cargo.lock",
    "gemfile.lock",
    "composer.lock",
}

SUPPORTED_EXTENSIONS = set(LANGUAGE_BY_EXTENSION)

CLONE_TIMEOUT_SECONDS = 120
PULL_TIMEOUT_SECONDS = 60


class RepositoryLoader:

    def __init__(
        self,
        storage_dir: str = "storage",
        max_repo_size_bytes: int | None = None,
    ):
        self.storage_dir = Path(
            storage_dir
        )

        self.storage_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.max_repo_size_bytes = (
            max_repo_size_bytes
            if max_repo_size_bytes is not None
            else settings.max_repo_size_mb * 1024 * 1024
        )

        self.skipped_counts = {
            "too_large": 0,
            "lock_file": 0,
            "invalid_utf8": 0,
            "generated": 0,
        }

    def _normalize_repo_url(
        self,
        repo_url: str,
    ) -> str:

        parsed = urlparse(repo_url)

        path = parsed.path.strip("/").lower()

        if path.endswith(".git"):
            path = path[:-4]

        return urlunparse(
            (
                parsed.scheme.lower(),
                parsed.netloc.lower(),
                f"/{path}",
                "",
                "",
                "",
            )
        )

    def _get_repository_id(
        self,
        repo_url: str,
    ) -> UUID:

        normalized_url = (
            self._normalize_repo_url(
                repo_url
            )
        )

        return uuid5(
            UUID(
                "6ba7b810-9dad-11d1-80b4-00c04fd430c8"
            ),
            normalized_url,
        )

    def _git_env(self) -> dict[str, str]:
        return {
            **os.environ,
            "GIT_TERMINAL_PROMPT": "0",
        }

    def _format_git_failure(
        self,
        action: str,
        stderr: str,
    ) -> str:
        lower = stderr.lower()
        if any(
            marker in lower
            for marker in (
                "not found",
                "could not read username",
                "authentication failed",
                "terminal prompts disabled",
                "repository not found",
                "403",
                "404",
            )
        ):
            return "Repository not found, or it is private."

        detail = (
            stderr.strip()
            or "Remote is unreachable or local branch diverged."
        )
        return f"Failed to {action} repository: {detail}"

    def _get_directory_size_bytes(
        self,
        directory: Path,
    ) -> int:
        return sum(
            path.stat().st_size
            for path in directory.rglob("*")
            if path.is_file()
        )

    def clone(
        self,
        repo_url: str,
    ):

        validate_git_url(repo_url)

        repo_id = (
            self._get_repository_id(
                repo_url
            )
        )

        destination_path = (
            self.storage_dir
            / str(repo_id)
        )

        git_env = self._git_env()

        if destination_path.exists():

            if not (
                destination_path / ".git"
            ).exists():

                raise RepositoryCloneError(
                    "Repository directory exists "
                    "but is not a Git repository."
                )

            try:
                result = subprocess.run(
                    [
                        "git",
                        "-C",
                        str(destination_path),
                        "pull",
                        "--ff-only",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=PULL_TIMEOUT_SECONDS,
                    env=git_env,
                )
            except subprocess.TimeoutExpired as exc:
                raise RepositoryCloneError(
                    f"Repository pull timed out after {PULL_TIMEOUT_SECONDS}s."
                ) from exc

            if result.returncode != 0:
                raise RepositoryCloneError(
                    self._format_git_failure(
                        "pull",
                        result.stderr,
                    )
                )

        else:

            try:
                result = subprocess.run(
                    [
                        "git",
                        "clone",
                        "--depth",
                        "1",
                        repo_url,
                        str(destination_path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=CLONE_TIMEOUT_SECONDS,
                    env=git_env,
                )
            except subprocess.TimeoutExpired as exc:
                shutil.rmtree(
                    destination_path,
                    ignore_errors=True,
                )
                raise RepositoryCloneError(
                    f"Repository clone timed out after {CLONE_TIMEOUT_SECONDS}s."
                ) from exc

            if result.returncode != 0:

                shutil.rmtree(
                    destination_path,
                    ignore_errors=True,
                )

                raise RepositoryCloneError(
                    self._format_git_failure(
                        "clone",
                        result.stderr,
                    )
                )

            # Size check runs after the download completes.
            repo_size = self._get_directory_size_bytes(
                destination_path
            )
            if repo_size > self.max_repo_size_bytes:
                shutil.rmtree(
                    destination_path,
                    ignore_errors=True,
                )
                limit_mb = self.max_repo_size_bytes // (1024 * 1024)
                raise RepositoryCloneError(
                    f"Repository exceeds the maximum allowed size of {limit_mb} MB."
                )

        return Repository(
            id=repo_id,
            path=destination_path,
        )

    def _is_lock_file(self, path: Path) -> bool:

        name = path.name.lower()

        return (
            name in LOCK_FILE_NAMES
            or name.endswith(".lock")
        )

    def _is_secret_file(self, path: Path) -> bool:

        name = path.name.lower()

        return (
            name == ".env"
            or name.startswith(".env.")
            or name.startswith("id_rsa")
            or path.suffix.lower() in {".pem", ".key", ".p12"}
        )

    def _is_ignored_artifact(self, path: Path) -> bool:

        name = path.name.lower()

        return (
            name.endswith(".min.js")
            or name.endswith(".min.css")
            or name.endswith(".map")
            or name.endswith(".snap")
        )

    def _is_generated_content(self, content: str) -> bool:
        header = "\n".join(content.splitlines()[:5]).lower()
        return "generated" in header or "do not edit" in header

    def discover_files(
        self,
        repository: Repository,
    ) -> list[Path]:

        self.skipped_counts["too_large"] = 0
        self.skipped_counts["lock_file"] = 0

        files = []

        for path in repository.path.rglob("*"):

            if not path.is_file():
                continue

            relative_parts = path.relative_to(repository.path).parts
            if any(
                part in IGNORED_DIRECTORIES
                for part in relative_parts
            ):
                continue

            if self._is_secret_file(path):
                continue

            if self._is_lock_file(path):
                self.skipped_counts["lock_file"] += 1
                continue

            if self._is_ignored_artifact(path):
                continue

            suffix = path.suffix.lower()
            if suffix not in SUPPORTED_EXTENSIONS:
                continue

            size_limit = (
                MAX_JSON_SIZE_BYTES
                if suffix == ".json"
                else MAX_FILE_SIZE_BYTES
            )
            if path.stat().st_size > size_limit:
                self.skipped_counts["too_large"] += 1
                continue

            files.append(path)

        return files

    def build_code_file(
        self,
        repository: Repository,
        file_path: Path,
    ) -> CodeFile:

        content = file_path.read_text(
            encoding="utf-8"
        )

        size = file_path.stat().st_size

        language = (
            LANGUAGE_BY_EXTENSION.get(
                file_path.suffix.lower()
            )
        )

        relative_path = (
            file_path.relative_to(
                repository.path
            )
        )

        return CodeFile(
            repository_id=repository.id,
            path=relative_path,
            language=language,
            content=content,
            size=size,
        )

    def build_code_files(
        self,
        repository,
        file_paths,
    ):
        self.skipped_counts["invalid_utf8"] = 0
        self.skipped_counts["generated"] = 0

        code_files = []

        for file_path in file_paths:
            try:
                code_file = self.build_code_file(
                    repository,
                    file_path,
                )
            except UnicodeDecodeError:
                self.skipped_counts["invalid_utf8"] += 1
                continue

            if self._is_generated_content(code_file.content):
                self.skipped_counts["generated"] += 1
                continue

            code_files.append(code_file)

        return code_files