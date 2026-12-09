"""Repository API schemas module."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain.repository import (
    GitRepositoryMetadata,
    PreparedRepository,
    RepositoryAcquisitionStatus,
    RepositoryScanResult,
    RepositoryScanStatistics,
    RepositorySnapshot,
    RepositorySourceType,
)
from app.enums import RepositoryIndexStatus
from app.schemas.indexing import IndexingJobResponse
from app.schemas.project import ProjectResponse


class InspectGitHubBranchesRequest(BaseModel):
    """Schema for requesting remote branches from a GitHub repository URL."""

    git_url: str = Field(
        ...,
        description="GitHub Repository URL, e.g. 'https://github.com/owner/repo.git'",
    )


class RemoteBranchesResponse(BaseModel):
    """Schema for returning available remote branches from GitHub."""

    git_url: str
    owner: str
    repo_name: str
    default_branch: str | None = None
    branches: list[str]


class RepositoryCreateRequest(BaseModel):
    """Track one branch of a GitHub repository in a workspace.

    Projects and ``auto_index`` are configured afterwards, on the repository.
    """

    model_config = ConfigDict(extra="forbid")

    git_url: str = Field(..., description="GitHub repository URL")
    branch_name: str = Field(..., min_length=1, description="Branch to track")


class RepositoryUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    auto_index: bool


class SimpleRepositoryResponse(BaseModel):
    """Repository (one branch) without relations."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    workspace_id: int
    name: str
    git_url: str
    branch_name: str
    head_commit_sha: str
    auto_index: bool
    index_status: RepositoryIndexStatus


class RepositoryResponse(SimpleRepositoryResponse):
    """Repository (one branch) with its projects and latest indexing job."""

    added_by_user_id: int | None = None
    created_at: datetime
    latest_job: IndexingJobResponse | None = None
    projects: list[ProjectResponse] = Field(default_factory=list)


__all__ = [
    "GitRepositoryMetadata",
    "InspectGitHubBranchesRequest",
    "PreparedRepository",
    "RemoteBranchesResponse",
    "RepositoryAcquisitionStatus",
    "RepositoryCreateRequest",
    "RepositoryResponse",
    "RepositoryUpdateRequest",
    "RepositoryScanResult",
    "RepositoryScanStatistics",
    "RepositorySnapshot",
    "RepositorySourceType",
    "SimpleRepositoryResponse",
]
