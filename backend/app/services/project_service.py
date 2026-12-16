"""Projects: a root directory and language inside a repository branch."""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import AppException, ErrorCode
from app.domain.source_file import SourceLanguage
from app.indexing.publish import retire_projects
from app.model.project import Project
from app.model.repository import Repository
from app.model.user import User
from app.schemas.project import (
    ProjectCreateRequest,
    ProjectResponse,
    ProjectUpdateRequest,
)
from app.services.access_control import assert_project_access, assert_repository_access
from app.services.index_status import assert_not_indexing
from app.services.repository_service import build_project_response


class ProjectService:
    """Project endpoints for an authenticated user."""

    def __init__(self, session: AsyncSession, current_user: User) -> None:
        self.session = session
        self.current_user = current_user

    async def list_projects(self, repo_id: int) -> list[ProjectResponse]:
        """List the projects of a repository."""
        repo = await assert_repository_access(self.session, self.current_user, repo_id)
        projects = await self.session.scalars(
            select(Project).where(Project.repo_id == repo.id).order_by(Project.path, Project.language)
        )
        return [build_project_response(p, repo) for p in projects]

    async def create_project(self, repo_id: int, payload: ProjectCreateRequest) -> ProjectResponse:
        """Add a project to a repository; it starts unindexed."""
        repo = await assert_repository_access(self.session, self.current_user, repo_id)
        await assert_not_indexing(self.session, repo.id)
        await self._assert_unique(repo.id, payload.path, payload.language)

        project = Project(repo_id=repo.id, path=payload.path, language=payload.language)
        self.session.add(project)
        await self.session.commit()
        return build_project_response(project, repo)

    async def update_project(self, project_id: int, payload: ProjectUpdateRequest) -> ProjectResponse:
        """Change a project's path or language; it must be indexed again."""
        project = await assert_project_access(self.session, self.current_user, project_id)
        repo = await self._get_repo(project)
        await assert_not_indexing(self.session, repo.id)

        await self.session.refresh(project)
        path = payload.path if payload.path is not None else project.path
        language = payload.language if payload.language is not None else project.language
        if (path, language) != (project.path, project.language):
            await self._assert_unique(repo.id, path, language)
            project.path = path
            project.language = language
            project.indexed_commit_sha = None
            await self.session.flush()
            await asyncio.to_thread(retire_projects, repo.workspace_id, {repo.id: [project_id]})
            await self.session.commit()

        return build_project_response(project, repo)

    async def delete_project(self, project_id: int) -> None:
        """Delete a project."""
        project = await assert_project_access(self.session, self.current_user, project_id)
        await assert_not_indexing(self.session, project.repo_id)
        repo = await self._get_repo(project)
        await self.session.delete(project)
        await self.session.flush()
        await asyncio.to_thread(retire_projects, repo.workspace_id, {repo.id: [project_id]})
        await self.session.commit()

    async def _get_repo(self, project: Project) -> Repository:
        repo = await self.session.get(Repository, project.repo_id)
        if repo is None:  # FK guarantees it exists
            raise AppException(error_code=ErrorCode.RESOURCE_NOT_FOUND)
        return repo

    async def _assert_unique(self, repo_id: int, path: str, language: SourceLanguage) -> None:
        existing = await self.session.scalar(
            select(Project.id).where(
                Project.repo_id == repo_id,
                Project.path == path,
                Project.language == language,
            )
        )
        if existing is not None:
            raise AppException(
                error_code=ErrorCode.RESOURCE_ALREADY_EXISTS,
                message=(f"Project '{path or '.'}' ({language}) already exists in repository {repo_id}."),
            )
