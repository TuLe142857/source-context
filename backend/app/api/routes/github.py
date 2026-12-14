"""GitHub helper routes."""

from fastapi import APIRouter

from app.api.deps import CurrentUser, GitHubAppServiceDep, RepositoryServiceDep
from app.api.response import APIResponse, build_error_docs, ResponseSuccessSchema
from app.core import ErrorCode
from app.schemas.repository import RemoteBranchesResponse
from app.schemas.webhook import GitHubInstallationInfoResponse

router = APIRouter(prefix="/github", tags=["GitHub"])


@router.get(
    "/branches",
    response_model=ResponseSuccessSchema[RemoteBranchesResponse],
    responses=build_error_docs(
        ErrorCode.BAD_REQUEST,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="List the branches of a GitHub repository, default branch first",
)
async def list_github_branches(
    git_url: str,
    repository_service: RepositoryServiceDep,
) -> APIResponse:
    data = await repository_service.inspect_remote_branches(git_url)
    return APIResponse.ok(data=data)


@router.get(
    "/installation",
    response_model=ResponseSuccessSchema[GitHubInstallationInfoResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Get the GitHub App (id, name) and its installation URL for the current user",
)
async def get_github_installation(
    current_user: CurrentUser,
    github_app_service: GitHubAppServiceDep,
    workspace_id: int | None = None,
) -> APIResponse:
    """``workspace_id`` is where GitHub sends the user back after installing the App."""
    data = await github_app_service.get_installation_info(current_user, workspace_id)
    return APIResponse.ok(data=data)
