from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class WorkspaceBase(BaseModel):
    workspace_name: str
    description: str | None = None


class WorkspaceCreate(WorkspaceBase):
    pass


class CreateWorkspaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_name: str
    description: str | None = None


class WorkspaceUpdate(BaseModel):
    workspace_name: str | None = None
    description: str | None = None


class WorkspaceResponse(WorkspaceBase):
    """A workspace with its timestamps and how many repositories and members it has."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    created_at: datetime
    updated_at: datetime = Field(
        description=(
            "Last change to the workspace, or a repository or member added or removed"
        )
    )
    repo_count: int = Field(description="Repositories (tracked branches)")
    member_count: int = Field(description="Members, owner included")


class AddMemberRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr | None = None
    user_id: int | None = None


class MemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    workspace_id: int | None = None
    project_id: int | None = None
    user_id: int
    email: str | None = None
    username: str | None = None
    full_name: str | None = None
