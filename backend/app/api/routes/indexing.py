"""Indexing job routes: trigger indexing of repository heads and follow the jobs."""

from typing import Annotated

from fastapi import APIRouter, Body, Query

from app.api.deps import IndexingServiceDep
from app.api.response import (
    APIResponse,
    build_error_docs,
    ResponsePaginationSchema,
    ResponseSuccessSchema,
)
from app.core import ErrorCode
from app.enums import IndexingJobStatus
from app.schemas.indexing import (
    IndexingJobResponse,
    TriggerIndexingRequest,
    TriggerWorkspaceIndexingRequest,
    WorkspaceIndexingResult,
)

router = APIRouter(tags=["Indexing"])

Page = Annotated[int, Query(ge=1)]
PerPage = Annotated[int, Query(ge=1, le=100)]


@router.post(
    "/repositories/{repository_id}/indexing-jobs",
    status_code=202,
    response_model=ResponseSuccessSchema[IndexingJobResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.BAD_REQUEST,
        ErrorCode.ACTION_CONFLICT,
        ErrorCode.ACTION_ALREADY_PERFORMED,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Index the head commit of a repository",
)
async def trigger_repository_indexing(
    repository_id: int,
    indexing_service: IndexingServiceDep,
    payload: Annotated[TriggerIndexingRequest | None, Body()] = None,
) -> APIResponse:
    data = await indexing_service.trigger_repository_indexing(
        repository_id, force=payload.force if payload else False
    )
    return APIResponse.ok(data=data, status_code=202)


@router.get(
    "/repositories/{repository_id}/indexing-jobs",
    response_model=ResponsePaginationSchema[IndexingJobResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="List the indexing jobs of a repository, newest first",
)
async def list_repository_indexing_jobs(
    repository_id: int,
    indexing_service: IndexingServiceDep,
    page: Page = 1,
    per_page: PerPage = 20,
    status: IndexingJobStatus | None = None,
) -> APIResponse:
    jobs, total = await indexing_service.list_repository_jobs(
        repository_id, page=page, per_page=per_page, status=status
    )
    return APIResponse.paginate(
        current_page=page, per_page=per_page, total_items=total, data=jobs
    )


@router.post(
    "/workspaces/{workspace_id}/indexing-jobs",
    status_code=202,
    response_model=ResponseSuccessSchema[WorkspaceIndexingResult],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Index the head commit of every repository of a workspace",
)
async def trigger_workspace_indexing(
    workspace_id: int,
    indexing_service: IndexingServiceDep,
    payload: Annotated[TriggerWorkspaceIndexingRequest | None, Body()] = None,
) -> APIResponse:
    data = await indexing_service.trigger_workspace_indexing(
        workspace_id, only_outdated=payload.only_outdated if payload else True
    )
    return APIResponse.ok(data=data, status_code=202)


@router.get(
    "/workspaces/{workspace_id}/indexing-jobs",
    response_model=ResponsePaginationSchema[IndexingJobResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="List the indexing jobs of a workspace, newest first",
)
async def list_workspace_indexing_jobs(
    workspace_id: int,
    indexing_service: IndexingServiceDep,
    page: Page = 1,
    per_page: PerPage = 20,
    status: IndexingJobStatus | None = None,
) -> APIResponse:
    jobs, total = await indexing_service.list_workspace_jobs(
        workspace_id, page=page, per_page=per_page, status=status
    )
    return APIResponse.paginate(
        current_page=page, per_page=per_page, total_items=total, data=jobs
    )


@router.get(
    "/indexing-jobs/{job_id}",
    response_model=ResponseSuccessSchema[IndexingJobResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Get one indexing job (poll its progress)",
)
async def get_indexing_job(
    job_id: int,
    indexing_service: IndexingServiceDep,
) -> APIResponse:
    data = await indexing_service.get_job(job_id)
    return APIResponse.ok(data=data)
