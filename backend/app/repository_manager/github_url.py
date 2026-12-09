"""Parsing and validation for public GitHub repository URLs."""

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import cast
from urllib.parse import unquote, urlparse

from app.repository_manager.exceptions import InvalidGitHubUrlError

GITHUB_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")


def is_valid_github_name(value: str) -> bool:
    """Return whether a GitHub owner or repository name is safe."""

    if value in {".", ".."}:
        return False

    return GITHUB_NAME_PATTERN.fullmatch(value) is not None


@dataclass(frozen=True, slots=True)
class GitHubRepositoryReference:
    """Normalized reference to one public GitHub repository."""

    owner: str
    repository: str

    @property
    def clone_url(self) -> str:
        """Return the normalized HTTPS clone URL."""

        return f"https://github.com/{self.owner}/{self.repository}.git"

    @property
    def repository_id(self) -> str:
        """Return a deterministic repository identifier."""

        return f"github__{self.owner.casefold()}__{self.repository.casefold()}"

    @property
    def workspace_directory_name(self) -> str:
        """Return the managed workspace directory name."""

        return self.repository_id


class GitHubUrlParser:
    """Validate and normalize public GitHub HTTPS URLs."""

    @staticmethod
    def parse(repository_url: str) -> GitHubRepositoryReference:
        """Parse a supported public GitHub repository URL."""

        parsed_url = urlparse(repository_url.strip())

        if parsed_url.scheme.lower() != "https":
            raise InvalidGitHubUrlError(repository_url)

        if parsed_url.hostname is None:
            raise InvalidGitHubUrlError(repository_url)

        if parsed_url.hostname.lower() not in {
            "github.com",
            "www.github.com",
        }:
            raise InvalidGitHubUrlError(repository_url)

        if parsed_url.username or parsed_url.password or parsed_url.port:
            raise InvalidGitHubUrlError(repository_url)

        if parsed_url.query or parsed_url.fragment:
            raise InvalidGitHubUrlError(repository_url)

        path_parts = [
            unquote(part) for part in parsed_url.path.strip("/").split("/") if part
        ]

        if len(path_parts) != 2:
            raise InvalidGitHubUrlError(repository_url)

        owner, repository = path_parts

        if repository.lower().endswith(".git"):
            repository = repository[:-4]

        if not is_valid_github_name(owner):
            raise InvalidGitHubUrlError(repository_url)

        if not is_valid_github_name(repository):
            raise InvalidGitHubUrlError(repository_url)

        return GitHubRepositoryReference(
            owner=owner,
            repository=repository,
        )


def normalize_git_url(repository_url: str) -> str:
    """Return the canonical form of a GitHub repository URL.

    Every URL stored in ``repositories.git_url`` or compared with it goes through
    this function, so ``https://github.com/Owner/Repo.git`` and
    ``https://www.github.com/owner/repo/`` match the same row.

    Args:
        repository_url (str): GitHub HTTPS URL, with or without ``.git``.

    Returns:
        str: ``https://github.com/<owner>/<repo>`` in lower case.

    Raises:
        InvalidGitHubUrlError: If the URL is not a supported GitHub repository URL.
    """
    ref = GitHubUrlParser.parse(repository_url)
    return f"https://github.com/{ref.owner}/{ref.repository}".lower()


def fetch_github_branches(owner: str, repository: str) -> list[str]:
    """Fetch remote branch names from GitHub API for a public repository.

    Args:
        owner: GitHub owner/organization name.
        repository: GitHub repository name.

    Returns:
        list[str]: List of branch names.
    """
    branches: list[str] = []
    page = 1
    while page <= 10:
        url = f"https://api.github.com/repos/{owner}/{repository}/branches?per_page=100&page={page}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Source-Context-Backend",
                "Accept": "application/vnd.github.v3+json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode("utf-8"))
                if not isinstance(data, list) or not data:
                    break
                for branch in data:
                    if isinstance(branch, dict) and "name" in branch:
                        branches.append(cast(str, branch["name"]))
                if len(data) < 100:
                    break
                page += 1
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
            break

    if branches:
        return branches
    return ["main", "master"]
