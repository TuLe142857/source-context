"""Authorization and workspace-scoping helpers for MCP endpoints and services."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import AppException, ErrorCode
from app.engine.graph.model import FileNodeModel, UASTNodeModel
from app.engine.graph.service import GraphService
from app.model.member import Member
from app.model.project import Project
from app.model.repository import Repository
from app.model.user import User
from app.model.workspace import Workspace


async def assert_workspace_access(
    db: AsyncSession,
    user: User,
    workspace_id: int,
) -> Workspace:
    """Verify that the user is an owner or member of the workspace.

    Args:
        db (AsyncSession): Async database session.
        user (User): Authenticated user or agent.
        workspace_id (int): Target workspace ID.

    Returns:
        Workspace: Verified workspace entity.

    Raises:
        AppException: 404 if workspace does not exist, 403 if access is denied.
    """
    stmt = select(Workspace).where(Workspace.id == workspace_id)
    workspace = (await db.scalars(stmt)).one_or_none()
    if workspace is None:
        raise AppException(
            error_code=ErrorCode.RESOURCE_NOT_FOUND,
            message=f"Workspace {workspace_id} not found.",
        )

    if workspace.owner_id == user.id:
        return workspace

    member_stmt = select(Member.user_id).where(
        Member.workspace_id == workspace_id,
        Member.user_id == user.id,
    )
    if (await db.scalars(member_stmt)).one_or_none() is None:
        raise AppException(
            error_code=ErrorCode.FORBIDDEN,
            message="Access denied. You do not have access to this workspace.",
        )

    return workspace


async def get_accessible_workspace_ids(db: AsyncSession, user: User) -> list[int]:
    """Return all workspace IDs owned by or shared with the user.

    Args:
        db (AsyncSession): Async database session.
        user (User): Authenticated user or agent.

    Returns:
        list[int]: Distinct accessible workspace IDs.
    """
    stmt = (
        select(Workspace.id)
        .distinct()
        .outerjoin(
            Member,
            (Member.workspace_id == Workspace.id) & (Member.user_id == user.id),
        )
        .where(
            (Workspace.owner_id == user.id) | Member.user_id.is_not(None),
        )
    )
    return list((await db.scalars(stmt)).all())


async def resolve_default_workspace_id(
    db: AsyncSession,
    user: User,
    workspace_id: int | None,
) -> int:
    """Resolve an optional workspace ID, auto-selecting when only one workspace is accessible.

    Args:
        db (AsyncSession): Async database session.
        user (User): Authenticated user or agent.
        workspace_id (int | None): Explicit workspace ID, or None to auto-resolve.

    Returns:
        int: Resolved workspace ID.

    Raises:
        AppException: 404 if the user has no accessible workspace, or 400 if multiple
            workspaces are accessible and ``workspace_id`` was omitted.
    """
    if workspace_id is not None:
        return workspace_id

    accessible = sorted(await get_accessible_workspace_ids(db, user))
    if len(accessible) == 1:
        return accessible[0]
    if not accessible:
        raise AppException(
            error_code=ErrorCode.RESOURCE_NOT_FOUND,
            message="No accessible workspace found.",
        )
    raise AppException(
        error_code=ErrorCode.BAD_REQUEST,
        message=(
            f"Multiple workspaces are accessible ({accessible}). Provide 'workspace_id' or call list_resources first."
        ),
    )


async def assert_repository_access(
    db: AsyncSession,
    user: User,
    repository_id: int,
    workspace_id: int | None = None,
) -> Repository:
    """Verify that the user can access a repository (optionally within a workspace).

    Args:
        db (AsyncSession): Async database session.
        user (User): Authenticated user or agent.
        repository_id (int): Target repository ID.
        workspace_id (int | None, optional): Optional workspace scope to enforce.

    Returns:
        Repository: Verified repository entity.

    Raises:
        AppException: 404 if not found (or not in workspace), 403 if access is denied.
    """
    if workspace_id is not None:
        await assert_workspace_access(db, user, workspace_id)

    repo = await db.get(Repository, repository_id)
    if repo is None:
        raise AppException(
            error_code=ErrorCode.RESOURCE_NOT_FOUND,
            message=f"Repository {repository_id} not found.",
        )

    if workspace_id is not None:
        if repo.workspace_id != workspace_id:
            raise AppException(
                error_code=ErrorCode.RESOURCE_NOT_FOUND,
                message=f"Repository {repository_id} not found in workspace {workspace_id}.",
            )
        return repo

    if repo.workspace_id not in await get_accessible_workspace_ids(db, user):
        raise AppException(
            error_code=ErrorCode.FORBIDDEN,
            message=f"Access denied to repository {repository_id}.",
        )

    return repo


async def resolve_workspace_project_ids(
    db: AsyncSession,
    user: User,
    workspace_id: int,
    repository_id: int | None = None,
    project_id: int | None = None,
) -> list[int]:
    """Verify workspace access and resolve project IDs strictly within that workspace.

    Args:
        db (AsyncSession): Async database session.
        user (User): Authenticated user or agent.
        workspace_id (int): Mandatory workspace ID.
        repository_id (int | None, optional): Optional repository filter within the workspace.
        project_id (int | None, optional): Optional project filter within the workspace.

    Returns:
        list[int]: Authorized project IDs belonging to the workspace (may be empty if the
            workspace has no projects yet).

    Raises:
        AppException: 403 if user lacks workspace access, 404 if workspace/repo/project is
            not found in the requested scope.
    """
    await assert_workspace_access(db, user, workspace_id)

    if repository_id is not None:
        await assert_repository_access(db, user, repository_id, workspace_id=workspace_id)

    stmt = (
        select(Project.id)
        .join(Repository, Project.repo_id == Repository.id)
        .where(Repository.workspace_id == workspace_id)
    )
    if repository_id is not None:
        stmt = stmt.where(Project.repo_id == repository_id)
    if project_id is not None:
        stmt = stmt.where(Project.id == project_id)

    project_ids = list((await db.scalars(stmt)).all())

    if project_id is not None and not project_ids:
        raise AppException(
            error_code=ErrorCode.RESOURCE_NOT_FOUND,
            message=f"Project {project_id} not found in workspace {workspace_id}.",
        )

    return GraphService.active_project_ids(project_ids)


async def resolve_workspace_project_repo_map(
    db: AsyncSession,
    user: User,
    workspace_id: int,
) -> dict[int, int]:
    """Verify workspace access and return a mapping of ``project_id -> repository_id``.

    Args:
        db (AsyncSession): Async database session.
        user (User): Authenticated user or agent.
        workspace_id (int): Mandatory workspace ID.

    Returns:
        dict[int, int]: Authorized project IDs mapped to their owning repository IDs.
    """
    await assert_workspace_access(db, user, workspace_id)

    stmt = (
        select(Project.id, Project.repo_id)
        .join(Repository, Project.repo_id == Repository.id)
        .where(Repository.workspace_id == workspace_id)
    )
    rows = (await db.execute(stmt)).all()
    mapping = {int(project_id): int(repo_id) for project_id, repo_id in rows}
    return {uid: mapping[uid] for uid in GraphService.active_project_ids(list(mapping))}


async def assert_project_access(
    db: AsyncSession,
    user: User,
    project_id: int,
    workspace_id: int | None = None,
) -> Project:
    """Verify that the user has access to the specified project.

    Args:
        db (AsyncSession): Async database session.
        user (User): Authenticated user or agent.
        project_id (int): Target project ID.
        workspace_id (int | None, optional): Optional workspace scope to enforce.

    Returns:
        Project: Verified project entity.

    Raises:
        AppException: 404 if project not found (or not in workspace), 403 if access denied.
    """
    row = (
        await db.execute(
            select(Project, Repository.workspace_id)
            .join(Repository, Project.repo_id == Repository.id)
            .where(Project.id == project_id)
        )
    ).one_or_none()
    if row is None:
        raise AppException(
            error_code=ErrorCode.RESOURCE_NOT_FOUND,
            message=f"Project {project_id} not found.",
        )
    project: Project = row[0]
    project_workspace_id: int = row[1]

    if workspace_id is not None:
        await assert_workspace_access(db, user, workspace_id)
        if project_workspace_id != workspace_id:
            raise AppException(
                error_code=ErrorCode.RESOURCE_NOT_FOUND,
                message=f"Project {project_id} not found in workspace {workspace_id}.",
            )
        return project

    if project_workspace_id not in await get_accessible_workspace_ids(db, user):
        raise AppException(
            error_code=ErrorCode.FORBIDDEN,
            message="Access denied. You do not have access to this project.",
        )

    return project


async def resolve_accessible_project_ids(
    db: AsyncSession,
    user: User,
    workspace_id: int | None = None,
    repository_id: int | None = None,
    project_id: int | None = None,
) -> list[int]:
    """Resolve authorized project IDs for endpoints where workspace_id may be optional.

    Never returns an unrestricted scope: when workspace_id is omitted, results are still
    strictly limited to workspaces accessible by the authenticated user.

    Args:
        db (AsyncSession): Async database session.
        user (User): Authenticated user or agent.
        workspace_id (int | None, optional): Optional workspace filter.
        repository_id (int | None, optional): Optional repository filter.
        project_id (int | None, optional): Optional project filter.

    Returns:
        list[int]: Authorized project IDs matching the requested scope.
    """
    if workspace_id is not None:
        return await resolve_workspace_project_ids(
            db,
            user,
            workspace_id,
            repository_id=repository_id,
            project_id=project_id,
        )

    if project_id is not None:
        project = await assert_project_access(db, user, project_id)
        if repository_id is not None and project.repo_id != repository_id:
            raise AppException(
                error_code=ErrorCode.RESOURCE_NOT_FOUND,
                message=f"Project {project_id} does not belong to repository {repository_id}.",
            )
        return GraphService.active_project_ids([project_id])

    if repository_id is not None:
        await assert_repository_access(db, user, repository_id)
        stmt = select(Project.id).where(Project.repo_id == repository_id)
        return GraphService.active_project_ids(list((await db.scalars(stmt)).all()))

    ws_ids = await get_accessible_workspace_ids(db, user)
    if not ws_ids:
        return []

    stmt = (
        select(Project.id).join(Repository, Project.repo_id == Repository.id).where(Repository.workspace_id.in_(ws_ids))
    )
    return GraphService.active_project_ids(list((await db.scalars(stmt)).all()))


async def assert_file_access(
    db: AsyncSession,
    user: User,
    graph_service: GraphService,
    file_id: str,
    allowed_project_ids: list[int] | None = None,
) -> FileNodeModel:
    """Verify that the user has access to a Neo4j file node.

    Args:
        db (AsyncSession): Async database session.
        user (User): Authenticated user or agent.
        graph_service (GraphService): Graph service instance.
        file_id (str): File node UID.
        allowed_project_ids (list[int] | None, optional): Pre-authorized project scope.

    Returns:
        FileNodeModel: Verified file node.

    Raises:
        AppException: 404 if file not found or outside workspace scope, 403 if forbidden.
    """
    file_node = graph_service.get_file_node(file_id)
    project_id = graph_service.get_file_project_id(file_id)
    if project_id is None:
        raise AppException(
            error_code=ErrorCode.FORBIDDEN,
            message="Access denied. File is not associated with an accessible project.",
        )

    if allowed_project_ids is not None:
        if project_id not in allowed_project_ids:
            raise AppException(
                error_code=ErrorCode.RESOURCE_NOT_FOUND,
                message=f"File '{file_id}' not found in the requested workspace scope.",
            )
        return file_node

    await assert_project_access(db, user, project_id)
    return file_node


async def assert_node_access(
    db: AsyncSession,
    user: User,
    graph_service: GraphService,
    node_id: str,
    allowed_project_ids: list[int] | None = None,
) -> tuple[UASTNodeModel, FileNodeModel | None]:
    """Verify that the user has access to a Neo4j UAST node.

    Args:
        db (AsyncSession): Async database session.
        user (User): Authenticated user or agent.
        graph_service (GraphService): Graph service instance.
        node_id (str): UAST node UID.
        allowed_project_ids (list[int] | None, optional): Pre-authorized project scope.

    Returns:
        tuple[UASTNodeModel, FileNodeModel | None]: Verified node and its parent file node.

    Raises:
        AppException: 404 if node not found or outside workspace scope, 403 if forbidden.
    """
    target_node = graph_service.get_uast_node(node_id)
    project_id = graph_service.get_node_project_id(node_id)
    if project_id is None:
        raise AppException(
            error_code=ErrorCode.FORBIDDEN,
            message="Access denied. Node is not associated with an accessible project.",
        )

    if allowed_project_ids is not None:
        if project_id not in allowed_project_ids:
            raise AppException(
                error_code=ErrorCode.RESOURCE_NOT_FOUND,
                message=f"Node '{node_id}' not found in the requested workspace scope.",
            )
    else:
        await assert_project_access(db, user, project_id)

    file_node = None
    if target_node.file_node_uid:
        try:
            file_node = graph_service.get_file_node(target_node.file_node_uid)
        except AppException:
            pass

    return target_node, file_node
