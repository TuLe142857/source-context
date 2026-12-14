"""Repository routes: one tracked branch of a GitHub repository in a workspace."""

from fastapi import APIRouter

from app.api.deps import RepositoryServiceDep
from app.api.response import APIResponse, build_error_docs, ResponseSuccessSchema
from app.core import ErrorCode
from app.enums import RepositoryIndexStatus
from app.schemas.repository import (
    RepositoryCreateRequest,
    RepositoryResponse,
    RepositoryUpdateRequest,
)

router = APIRouter(tags=["Repositories"])


@router.get(
    "/workspaces/{workspace_id}/repositories",
    response_model=ResponseSuccessSchema[list[RepositoryResponse]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="List the repositories of a workspace, with projects and index status",
)
async def list_repositories(
    workspace_id: int,
    repository_service: RepositoryServiceDep,
    git_url: str | None = None,
    branch_name: str | None = None,
    index_status: RepositoryIndexStatus | None = None,
    auto_index: bool | None = None,
) -> APIResponse:
    data = await repository_service.list_repositories(
        workspace_id,
        git_url=git_url,
        branch_name=branch_name,
        index_status=index_status,
        auto_index=auto_index,
    )
    return APIResponse.ok(data=data)


@router.post(
    "/workspaces/{workspace_id}/repositories",
    status_code=201,
    response_model=ResponseSuccessSchema[RepositoryResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.BAD_REQUEST,
        ErrorCode.RESOURCE_ALREADY_EXISTS,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Track one branch of a GitHub repository in a workspace",
)
async def add_repository(
    workspace_id: int,
    payload: RepositoryCreateRequest,
    repository_service: RepositoryServiceDep,
) -> APIResponse:
    data = await repository_service.add_repository(workspace_id, payload)
    return APIResponse.ok(data=data, status_code=201)


@router.get(
    "/repositories/{repository_id}",
    response_model=ResponseSuccessSchema[RepositoryResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Get a repository with its projects and latest indexing job",
)
async def get_repository(
    repository_id: int,
    repository_service: RepositoryServiceDep,
) -> APIResponse:
    data = await repository_service.get_repository(repository_id)
    return APIResponse.ok(data=data)


@router.patch(
    "/repositories/{repository_id}",
    response_model=ResponseSuccessSchema[RepositoryResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Change repository settings (auto_index)",
)
async def update_repository(
    repository_id: int,
    payload: RepositoryUpdateRequest,
    repository_service: RepositoryServiceDep,
) -> APIResponse:
    data = await repository_service.update_repository(repository_id, payload)
    return APIResponse.ok(data=data)


@router.delete(
    "/repositories/{repository_id}",
    response_model=ResponseSuccessSchema[None],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.RESOURCE_IN_USE,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Delete a repository with its projects and indexing jobs",
)
async def delete_repository(
    repository_id: int,
    repository_service: RepositoryServiceDep,
) -> APIResponse:
    await repository_service.delete_repository(repository_id)
    return APIResponse.ok(message="Repository deleted successfully")


@router.post(
    "/repositories/{repository_id}/sync",
    response_model=ResponseSuccessSchema[RepositoryResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.BAD_REQUEST,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Read the branch head from GitHub; auto-index it if it moved",
)
async def sync_repository_head(
    repository_id: int,
    repository_service: RepositoryServiceDep,
) -> APIResponse:
    data = await repository_service.sync_head(repository_id)
    return APIResponse.ok(data=data)
