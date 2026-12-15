from fastapi import APIRouter

from app.api.deps import VectorServiceDep
from app.api.response import APIResponse, ResponseSuccessSchema, build_error_docs
from app.core import ErrorCode
from app.schemas.vector import VectorSearchRequest, VectorSearchResult

router = APIRouter(prefix="/vector", tags=["Vector"])


@router.post(
    "/search/repositories/{repository_id}",
    response_model=ResponseSuccessSchema[list[VectorSearchResult]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Search code chunks within a repository (one tracked branch)",
)
async def search_repository(
    repository_id: int,
    request: VectorSearchRequest,
    vector_service: VectorServiceDep,
) -> APIResponse:
    results = await vector_service.search_repository(
        repository_id=repository_id,
        query=request.query,
        top_k=request.top_k,
        include_tests=request.include_tests,
    )
    return APIResponse.ok(data=[item.model_dump(exclude_none=True) for item in results])


@router.post(
    "/search/workspaces/{workspace_id}",
    response_model=ResponseSuccessSchema[list[VectorSearchResult]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Search code chunks across a workspace",
)
async def search_workspace(
    workspace_id: int,
    request: VectorSearchRequest,
    vector_service: VectorServiceDep,
) -> APIResponse:
    results = await vector_service.search(
        workspace_id=workspace_id,
        query=request.query,
        top_k=request.top_k,
        include_tests=request.include_tests,
    )
    return APIResponse.ok(data=[item.model_dump(exclude_none=True) for item in results])
