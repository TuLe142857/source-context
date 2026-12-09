from fastapi import APIRouter

from app.core import (
    APIResponse,
    ErrorCode,
    ResponseSuccessSchema,
    build_error_docs,
)
from app.schemas.general import (
    ProjectsRequest,
    RepositoryOverviewRequest,
    RepositoryOverviewResponse,
    RepositoryRequest,
)
from app.schemas.project import ProjectResponse
from app.schemas.repository import SimpleRepositoryResponse
from app.schemas.workspace import WorkspaceResponse
from app.api.deps import GeneralServiceDep

router = APIRouter(prefix="/general", tags=["General"])


@router.get(
    "/workspaces",
    response_model=ResponseSuccessSchema[list[WorkspaceResponse]],
    responses=build_error_docs(
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Get user workspaces",
)
async def get_workspaces(
    general_service: GeneralServiceDep,
) -> APIResponse:
    workspaces = await general_service.get_workspaces()
    return APIResponse.ok(data=workspaces)


@router.post(
    "/repositories",
    response_model=ResponseSuccessSchema[list[SimpleRepositoryResponse]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Get workspace repositories (one per tracked branch)",
)
async def get_repositories(
    payload: RepositoryRequest,
    general_service: GeneralServiceDep,
) -> APIResponse:
    repos = await general_service.get_repositories(payload.workspace_id)
    return APIResponse.ok(data=repos)


@router.post(
    "/projects",
    response_model=ResponseSuccessSchema[list[ProjectResponse]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Get projects of a repository",
)
async def get_projects(
    payload: ProjectsRequest,
    general_service: GeneralServiceDep,
) -> APIResponse:
    projects = await general_service.get_projects(repository_id=payload.repository_id)
    return APIResponse.ok(data=projects)


@router.post(
    "/repository-overview",
    response_model=ResponseSuccessSchema[RepositoryOverviewResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Get repository overview and technical profile",
)
async def get_repository_overview(
    payload: RepositoryOverviewRequest,
    general_service: GeneralServiceDep,
) -> APIResponse:
    overview = await general_service.get_repository_overview(
        repository_id=payload.repository_id,
        workspace_id=payload.workspace_id,
        include_readme=payload.include_readme,
    )
    return APIResponse.ok(data=overview)
