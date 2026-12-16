from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.api.deps import CurrentAgent, DBSession, GraphServiceDep
from app.api.response import APIResponse, ResponseSuccessSchema, build_error_docs
from app.core import ErrorCode
from app.services.access_control import assert_project_access

router = APIRouter(prefix="/api-map", tags=["API Map"])


class ApiEndpointResponse(BaseModel):
    id: str
    protocol: str
    signature: str | None
    framework: str | None
    file_id: str | None
    file_path: str | None
    handler_node_id: str | None
    handler_name: str | None
    start_line: int | None
    """1-based line of the handler node."""
    caller_count: int
    details: dict[str, Any]
    """Protocol-specific fields, e.g. REST: ``http_method``, ``path``, ``path_params``."""
    metadata: dict[str, Any]


class ApiCallResponse(BaseModel):
    id: str
    protocol: str
    signature: str | None
    library: str | None
    target_hint: str | None
    is_dynamic: bool
    file_id: str | None
    file_path: str | None
    call_node_id: str | None
    scope: str | None
    start_line: int | None
    """1-based line of the call node."""
    targets: list[dict[str, Any]]
    """Endpoints the call resolves to: ``endpoint_id``, ``project_id``, ``signature``,
    ``rule``, ``confidence``. Empty when unresolved."""
    details: dict[str, Any]
    """Protocol-specific fields, e.g. REST: ``http_method``, ``path``."""
    metadata: dict[str, Any]


@router.get(
    "/projects/{project_id}/endpoints",
    summary="List API endpoints served by a project",
    response_model=ResponseSuccessSchema[list[ApiEndpointResponse]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def get_project_endpoints(
    project_id: int,
    graph_service: GraphServiceDep,
    db: DBSession,
    user: CurrentAgent,
    include_tests: bool = Query(
        default=False,
        description="Include API endpoints in test files when True (default False).",
    ),
    path_prefix: str | None = Query(
        default=None,
        description="Optional filter matched against endpoint signature/path or file path.",
    ),
) -> APIResponse:
    await assert_project_access(db, user, project_id)
    return APIResponse.ok(
        graph_service.list_api_endpoints_in_project(
            project_id,
            include_tests=include_tests,
            path_prefix=path_prefix,
        )
    )


@router.get(
    "/projects/{project_id}/calls",
    summary="List API calls made by a project",
    response_model=ResponseSuccessSchema[list[ApiCallResponse]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def get_project_calls(
    project_id: int,
    graph_service: GraphServiceDep,
    db: DBSession,
    user: CurrentAgent,
) -> APIResponse:
    await assert_project_access(db, user, project_id)
    return APIResponse.ok(graph_service.list_api_calls_in_project(project_id))
