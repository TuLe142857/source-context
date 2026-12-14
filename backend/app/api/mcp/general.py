from typing import Annotated

from fastapi import APIRouter, Query

from app.api.response import APIResponse, build_error_docs, ResponseSuccessSchema
from app.core import ErrorCode
from app.schemas.general import ResourceWorkspaceNode
from app.api.deps import GeneralServiceDep

router = APIRouter(prefix="/general", tags=["General"])


@router.get(
    "/resources",
    response_model=ResponseSuccessSchema[list[ResourceWorkspaceNode]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="List the user's workspaces, repositories and projects as one tree",
)
async def list_resources(
    general_service: GeneralServiceDep,
    workspace_id: Annotated[
        int | None,
        Query(ge=1, description="Only return this workspace."),
    ] = None,
) -> APIResponse:
    resources = await general_service.list_resources(workspace_id=workspace_id)
    return APIResponse.ok(data=resources)
