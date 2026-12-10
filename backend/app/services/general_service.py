from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.model.project import Project
from app.model.repository import Repository
from app.model.user import User
from app.model.workspace import Workspace
from app.schemas.general import (
    ResourceProjectNode,
    ResourceRepositoryNode,
    ResourceWorkspaceNode,
)
from app.services.access_control import (
    assert_workspace_access,
    get_accessible_workspace_ids,
)


class GeneralService:
    def __init__(self, session: AsyncSession, current_agent: User) -> None:
        self.session = session
        self.current_agent = current_agent

    async def list_resources(
        self, workspace_id: int | None = None
    ) -> list[ResourceWorkspaceNode]:
        """List the user's workspaces with their repositories and projects.

        Args:
            workspace_id (int | None, optional): Only return this workspace.
                Defaults to None (every accessible workspace).

        Returns:
            list[ResourceWorkspaceNode]: Workspace -> repository -> project tree.

        Raises:
            AppException: 404 / 403 if ``workspace_id`` is given and not accessible.
        """
        if workspace_id is not None:
            await assert_workspace_access(
                self.session, self.current_agent, workspace_id
            )
            ws_ids = [workspace_id]
        else:
            ws_ids = await get_accessible_workspace_ids(
                self.session, self.current_agent
            )
        if not ws_ids:
            return []

        workspaces = list(
            await self.session.scalars(
                select(Workspace).where(Workspace.id.in_(ws_ids)).order_by(Workspace.id)
            )
        )
        repos = list(
            await self.session.scalars(
                select(Repository)
                .where(Repository.workspace_id.in_(ws_ids))
                .order_by(Repository.git_url, Repository.branch_name)
            )
        )
        projects: list[Project] = []
        if repos:
            projects = list(
                await self.session.scalars(
                    select(Project)
                    .where(Project.repo_id.in_([r.id for r in repos]))
                    .order_by(Project.path, Project.language)
                )
            )

        projects_by_repo: dict[int, list[ResourceProjectNode]] = defaultdict(list)
        for p in projects:
            projects_by_repo[p.repo_id].append(
                ResourceProjectNode(
                    id=p.id,
                    path=p.path,
                    language=p.language,
                )
            )

        repos_by_ws: dict[int, list[ResourceRepositoryNode]] = defaultdict(list)
        for r in repos:
            repos_by_ws[r.workspace_id].append(
                ResourceRepositoryNode(
                    id=r.id,
                    git_url=r.git_url,
                    branch_name=r.branch_name,
                    projects=projects_by_repo[r.id],
                )
            )

        return [
            ResourceWorkspaceNode(
                id=w.id,
                workspace_name=w.workspace_name,
                description=w.description,
                repositories=repos_by_ws[w.id],
            )
            for w in workspaces
        ]
