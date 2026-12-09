"""Repository Manager and Profile Extractor package."""

from app.repository_manager.github_url import (
    GitHubRepositoryReference,
    GitHubUrlParser,
    fetch_github_branches,
    normalize_git_url,
)
from app.repository_manager.manager import (
    RepositoryManager,
    clone_private_repo,
    download_repo_tarball,
    get_installation_token,
    get_repo_details,
    get_repo_profile,
    list_authorized_repos,
    post_download_metadata_hook,
)
from app.repository_manager.profile_extractor import (
    RepoProfileResult,
    RepoProfileService,
    SubrepoProfileResult,
    extract_subproject_profile,
)
from app.repository_manager.resolver import resolve_repository_installation_id

__all__ = [
    "GitHubRepositoryReference",
    "GitHubUrlParser",
    "RepoProfileResult",
    "RepoProfileService",
    "RepositoryManager",
    "SubrepoProfileResult",
    "clone_private_repo",
    "download_repo_tarball",
    "extract_subproject_profile",
    "fetch_github_branches",
    "get_installation_token",
    "get_repo_details",
    "get_repo_profile",
    "list_authorized_repos",
    "normalize_git_url",
    "post_download_metadata_hook",
    "resolve_repository_installation_id",
]
