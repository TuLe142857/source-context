from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.enums import IndexingJobStatus


class TriggerIndexingRequest(BaseModel):
    """Body of ``POST /repositories/{id}/indexing-jobs``."""

    model_config = ConfigDict(extra="forbid")

    force: bool = Field(
        default=False,
        description="Index the head commit again even if every project is already indexed at it.",
    )


class TriggerWorkspaceIndexingRequest(BaseModel):
    """Body of ``POST /workspaces/{id}/indexing-jobs``."""

    model_config = ConfigDict(extra="forbid")

    only_outdated: bool = Field(
        default=True,
        description="Only repositories whose status is UNINDEXED, OUTDATED or FAILED.",
    )


class IndexingJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    repo_id: int
    commit_sha: str
    status: IndexingJobStatus
    progress_pct: int
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class SkippedRepository(BaseModel):
    repo_id: int
    reason: str = Field(description="PROCESSING, NO_PROJECTS or UP_TO_DATE")


class WorkspaceIndexingResult(BaseModel):
    created: list[IndexingJobResponse] = Field(default_factory=list)
    skipped: list[SkippedRepository] = Field(default_factory=list)
