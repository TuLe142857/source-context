"""Project routes: a root directory and language inside a repository."""

from fastapi import APIRouter

from app.api.deps import ProjectServiceDep
from app.api.response import APIResponse, build_error_docs, ResponseSuccessSchema
from app.core import ErrorCode
from app.schemas.project import (
    ProjectCreateRequest,
    ProjectResponse,
    ProjectUpdateRequest,
)

router = APIRouter(tags=["Projects"])


@router.get(
    "/repositories/{repository_id}/projects",
    response_model=ResponseSuccessSchema[list[ProjectResponse]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="List the projects of a repository",
)
async def list_projects(
    repository_id: int,
    project_service: ProjectServiceDep,
) -> APIResponse:
    data = await project_service.list_projects(repository_id)
    return APIResponse.ok(data=data)


@router.post(
    "/repositories/{repository_id}/projects",
    status_code=201,
    response_model=ResponseSuccessSchema[ProjectResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.RESOURCE_ALREADY_EXISTS,
        ErrorCode.RESOURCE_IN_USE,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Add a project to a repository",
)
async def create_project(
    repository_id: int,
    payload: ProjectCreateRequest,
    project_service: ProjectServiceDep,
) -> APIResponse:
    data = await project_service.create_project(repository_id, payload)
    return APIResponse.ok(data=data, status_code=201)


@router.patch(
    "/projects/{project_id}",
    response_model=ResponseSuccessSchema[ProjectResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.RESOURCE_ALREADY_EXISTS,
        ErrorCode.RESOURCE_IN_USE,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Change a project's path or language",
)
async def update_project(
    project_id: int,
    payload: ProjectUpdateRequest,
    project_service: ProjectServiceDep,
) -> APIResponse:
    data = await project_service.update_project(project_id, payload)
    return APIResponse.ok(data=data)


@router.delete(
    "/projects/{project_id}",
    response_model=ResponseSuccessSchema[None],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.RESOURCE_IN_USE,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Delete a project",
)
async def delete_project(
    project_id: int,
    project_service: ProjectServiceDep,
) -> APIResponse:
    await project_service.delete_project(project_id)
    return APIResponse.ok(message="Project deleted successfully")
