"""Repositories: one tracked branch of a GitHub repository in a workspace."""

import asyncio
import logging
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import AppException, ErrorCode
from app.enums import RepositoryIndexStatus
from app.indexing.publish import retire_projects
from app.model.project import Project
from app.model.repository import Repository
from app.model.user import User
from app.model.workspace import Workspace
from app.repository_manager import RepositoryManager
from app.repository_manager.github_url import (
    GitHubUrlParser,
    fetch_github_branches,
    normalize_git_url,
)
from app.repository_manager.resolver import resolve_repository_installation_id
from app.schemas.indexing import IndexingJobResponse
from app.schemas.project import ProjectResponse
from app.schemas.repository import (
    RemoteBranchesResponse,
    RepositoryCreateRequest,
    RepositoryResponse,
    RepositoryUpdateRequest,
)
from app.services.access_control import (
    assert_repository_access,
    assert_workspace_access,
)
from app.services.index_status import (
    assert_not_indexing,
    get_project_index_status,
    get_repository_index_states,
)
from app.services.indexing_service import (
    IndexingRejectedError,
    enqueue_repository_index,
)
from app.services.workspace_service import touch_workspace
from app.util.git_util import fetch_remote_branches_via_git, get_latest_commit_hash

logger = logging.getLogger(__name__)


async def build_repository_responses(db: AsyncSession, repos: Sequence[Repository]) -> list[RepositoryResponse]:
    """Build API responses with computed index status, latest job and projects.

    Args:
        db (AsyncSession): Async database session.
        repos (Sequence[Repository]): Repositories, in the wanted order.

    Returns:
        list[RepositoryResponse]: One response per repository.
    """
    if not repos:
        return []

    states = await get_repository_index_states(db, repos)
    projects_by_repo: dict[int, list[Project]] = {repo.id: [] for repo in repos}
    for project in await db.scalars(
        select(Project).where(Project.repo_id.in_(projects_by_repo)).order_by(Project.path, Project.language)
    ):
        projects_by_repo[project.repo_id].append(project)

    responses: list[RepositoryResponse] = []
    for repo in repos:
        state = states[repo.id]
        responses.append(
            RepositoryResponse(
                id=repo.id,
                workspace_id=repo.workspace_id,
                name=repo.name,
                git_url=repo.git_url,
                branch_name=repo.branch_name,
                head_commit_sha=repo.head_commit_sha,
                auto_index=repo.auto_index,
                index_status=state.status,
                added_by_user_id=repo.added_by_user_id,
                created_at=repo.created_at,
                latest_job=(
                    IndexingJobResponse.model_validate(state.latest_job) if state.latest_job is not None else None
                ),
                projects=[build_project_response(project, repo) for project in projects_by_repo[repo.id]],
            )
        )
    return responses


def build_project_response(project: Project, repo: Repository) -> ProjectResponse:
    """Build the API response of a project of ``repo``."""
    return ProjectResponse(
        id=project.id,
        repo_id=project.repo_id,
        path=project.path,
        language=project.language,
        indexed_commit_sha=project.indexed_commit_sha,
        index_status=get_project_index_status(project, repo),
    )


class RepositoryService:
    """Repository endpoints for an authenticated user."""

    def __init__(self, session: AsyncSession, current_user: User) -> None:
        self.session = session
        self.current_user = current_user

    async def inspect_remote_branches(self, git_url: str) -> RemoteBranchesResponse:
        """List the branches of a GitHub repository, default branch first."""
        try:
            ref = GitHubUrlParser.parse(git_url)
        except Exception as exc:
            raise AppException(
                error_code=ErrorCode.BAD_REQUEST,
                message=f"Invalid GitHub URL provided: {exc}",
            ) from exc

        installation_id = self.current_user.github_installation_id

        # 1. Try git ls-remote first (fast, complete branch list without GitHub REST rate limits)
        branches = fetch_remote_branches_via_git(ref.clone_url, installation_id=installation_id)

        # 2. Try RepositoryManager (paginated GitHub API with or without auth token)
        if not branches:
            try:
                branches = RepositoryManager().list_branches(ref.owner, ref.repository, installation_id=installation_id)
            except Exception:
                branches = []

        # 3. Fallback to public GitHub API fetcher
        if not branches:
            branches = fetch_github_branches(ref.owner, ref.repository)

        default_branch: str | None = None
        try:
            details = RepositoryManager().get_repo_details(
                ref.owner, ref.repository, token_or_installation_id=installation_id
            )
            default_branch = details.get("default_branch")
        except Exception as exc:
            logger.debug("Could not read default branch of %s: %s", git_url, exc)

        priority = {default_branch: 0, "main": 1, "master": 2}
        branches = sorted(
            dict.fromkeys(branches),
            key=lambda b: (priority.get(b, 3), b.lower()),
        )

        return RemoteBranchesResponse(
            git_url=normalize_git_url(git_url),
            owner=ref.owner,
            repo_name=ref.repository,
            default_branch=default_branch,
            branches=branches,
        )

    async def add_repository(self, workspace_id: int, payload: RepositoryCreateRequest) -> RepositoryResponse:
        """Track one branch of a GitHub repository in a workspace."""
        await assert_workspace_access(self.session, self.current_user, workspace_id)

        try:
            ref = GitHubUrlParser.parse(payload.git_url)
        except Exception as exc:
            raise AppException(
                error_code=ErrorCode.BAD_REQUEST,
                message=f"Invalid GitHub URL provided: {exc}",
            ) from exc
        git_url = normalize_git_url(payload.git_url)
        branch_name = payload.branch_name.strip()

        existing = await self.session.scalar(
            select(Repository.id).where(
                Repository.workspace_id == workspace_id,
                Repository.git_url == git_url,
                Repository.branch_name == branch_name,
            )
        )
        if existing is not None:
            raise AppException(
                error_code=ErrorCode.RESOURCE_ALREADY_EXISTS,
                message=(f"Branch '{branch_name}' of {git_url} is already in this workspace (repository {existing})."),
            )

        repo = Repository(
            workspace_id=workspace_id,
            name=f"{ref.owner}/{ref.repository}",
            git_url=git_url,
            branch_name=branch_name,
            added_by_user_id=self.current_user.id,
        )
        repo.head_commit_sha = await self._fetch_head_commit_sha(repo)
        self.session.add(repo)
        await touch_workspace(self.session, workspace_id)
        await self.session.commit()

        return (await build_repository_responses(self.session, [repo]))[0]

    async def list_repositories(
        self,
        workspace_id: int,
        git_url: str | None = None,
        branch_name: str | None = None,
        index_status: RepositoryIndexStatus | None = None,
        auto_index: bool | None = None,
    ) -> list[RepositoryResponse]:
        """List the repositories of a workspace, optionally filtered."""
        await assert_workspace_access(self.session, self.current_user, workspace_id)

        stmt = select(Repository).where(Repository.workspace_id == workspace_id)
        if git_url is not None:
            try:
                stmt = stmt.where(Repository.git_url == normalize_git_url(git_url))
            except Exception:
                return []
        if branch_name is not None:
            stmt = stmt.where(Repository.branch_name == branch_name)
        if auto_index is not None:
            stmt = stmt.where(Repository.auto_index == auto_index)

        repos = list(await self.session.scalars(stmt.order_by(Repository.name, Repository.branch_name)))
        responses = await build_repository_responses(self.session, repos)
        if index_status is not None:
            responses = [r for r in responses if r.index_status == index_status]
        return responses

    async def get_repository(self, repo_id: int) -> RepositoryResponse:
        """Return one repository with its projects and latest job."""
        repo = await assert_repository_access(self.session, self.current_user, repo_id)
        return (await build_repository_responses(self.session, [repo]))[0]

    async def update_repository(self, repo_id: int, payload: RepositoryUpdateRequest) -> RepositoryResponse:
        """Change the settings of a repository (only ``auto_index``)."""
        repo = await assert_repository_access(self.session, self.current_user, repo_id)
        repo.auto_index = payload.auto_index
        await self.session.commit()
        return (await build_repository_responses(self.session, [repo]))[0]

    async def delete_repository(self, repo_id: int) -> None:
        """Delete a repository with its projects, jobs and profile."""
        repo = await assert_repository_access(self.session, self.current_user, repo_id)
        workspace_id = repo.workspace_id
        # Same parent-before-child lock order as a workspace cascade.
        await self.session.scalar(select(Workspace.id).where(Workspace.id == workspace_id).with_for_update())
        await assert_not_indexing(self.session, repo.id)
        project_ids = list(await self.session.scalars(select(Project.id).where(Project.repo_id == repo_id)))
        await self.session.delete(repo)
        await touch_workspace(self.session, workspace_id)
        await self.session.flush()
        await asyncio.to_thread(retire_projects, workspace_id, {repo_id: project_ids})
        await self.session.commit()

    async def sync_head(self, repo_id: int) -> RepositoryResponse:
        """Read the branch head from GitHub; auto-index it if it moved."""
        repo = await assert_repository_access(self.session, self.current_user, repo_id)
        head_sha = await self._fetch_head_commit_sha(repo)
        if head_sha != repo.head_commit_sha:
            repo.head_commit_sha = head_sha
            await self.session.commit()
            if repo.auto_index:
                try:
                    await enqueue_repository_index(self.session, repo)
                except IndexingRejectedError as exc:
                    logger.info(
                        "Head of repo_id=%d moved but not indexed: %s",
                        repo.id,
                        exc.reason,
                    )
        return (await build_repository_responses(self.session, [repo]))[0]

    async def _fetch_head_commit_sha(self, repo: Repository) -> str:
        installation_id = await resolve_repository_installation_id(db=self.session, repo=repo)
        head_sha = get_latest_commit_hash(
            repo_url=repo.git_url,
            branch_name=repo.branch_name,
            installation_id=installation_id,
        )
        if not head_sha:
            raise AppException(
                error_code=ErrorCode.BAD_REQUEST,
                message=(
                    f"Branch '{repo.branch_name}' not found in {repo.git_url}, or the repository is not accessible."
                ),
            )
        return head_sha
