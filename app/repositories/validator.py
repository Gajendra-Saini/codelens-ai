# This file validates whether a GitHub repository URL is valid.
# It is the first validation step after the user provides a repository URL.

from urllib.parse import urlparse

from app.core.exceptions import InvalidRepositoryUrlError


EXPECTED_GITHUB_URL_ERROR = (
    "Invalid GitHub repository URL. "
    "Expected format: https://github.com/<owner>/<repo>"
)


def is_valid_git_url(repo_url: str) -> bool:
    parsed = urlparse(repo_url)

    if parsed.scheme.lower() != "https":
        return False

    if parsed.netloc.lower() != "github.com":
        return False

    parts = [p for p in parsed.path.strip("/").split("/") if p]

    if len(parts) != 2:
        return False

    return True


def validate_git_url(repo_url: str) -> None:
    if not is_valid_git_url(repo_url):
        raise InvalidRepositoryUrlError(EXPECTED_GITHUB_URL_ERROR)