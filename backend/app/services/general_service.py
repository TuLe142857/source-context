from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.model.user import User
from app.model.project import Project
from app.model.repository import Repository
from app.model.workspace import Workspace
from app.schemas.project import ProjectResponse
from app.schemas.repository import SimpleRepositoryResponse
from app.schemas.workspace import WorkspaceResponse
from app.services.access_control import (
    assert_repository_access,
    assert_workspace_access,
    get_accessible_workspace_ids,
)
from app.services.index_status import get_repository_index_states
from app.services.repository_service import build_project_response


class GeneralService:
    def __init__(self, session: AsyncSession, current_agent: User) -> None:
        self.session = session
        self.current_agent = current_agent

    async def get_workspaces(self) -> list[WorkspaceResponse]:
        ws_ids = await get_accessible_workspace_ids(self.session, self.current_agent)
        if not ws_ids:
            return []
        stmt = select(Workspace).where(Workspace.id.in_(ws_ids))
        results = await self.session.scalars(stmt)
        workspaces = list(results.all())
        return [WorkspaceResponse.model_validate(w) for w in workspaces]

    async def get_repositories(
        self, workspace_id: int
    ) -> list[SimpleRepositoryResponse]:
        """List the repositories (one per tracked branch) of a workspace."""
        await assert_workspace_access(self.session, self.current_agent, workspace_id)
        repos = list(
            await self.session.scalars(
                select(Repository)
                .where(Repository.workspace_id == workspace_id)
                .order_by(Repository.name, Repository.branch_name)
            )
        )
        states = await get_repository_index_states(self.session, repos)
        return [
            SimpleRepositoryResponse(
                id=r.id,
                workspace_id=r.workspace_id,
                name=r.name,
                git_url=r.git_url,
                branch_name=r.branch_name,
                head_commit_sha=r.head_commit_sha,
                auto_index=r.auto_index,
                index_status=states[r.id].status,
            )
            for r in repos
        ]

    async def get_projects(self, repository_id: int) -> list[ProjectResponse]:
        """List the projects of a repository."""
        repo = await assert_repository_access(
            self.session, self.current_agent, repository_id
        )
        projects = await self.session.scalars(
            select(Project)
            .where(Project.repo_id == repo.id)
            .order_by(Project.path, Project.language)
        )
        return [build_project_response(p, repo) for p in projects]
