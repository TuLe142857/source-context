"""Schemas of the MCP ``/general`` endpoints."""

from pydantic import BaseModel, Field

from app.domain.source_file import SourceLanguage


class ResourceProjectNode(BaseModel):
    """A project (root directory + language) inside a repository."""

    id: int
    path: str
    language: SourceLanguage


class ResourceRepositoryNode(BaseModel):
    """A repository: one tracked branch of a GitHub repository."""

    id: int
    git_url: str
    branch_name: str
    projects: list[ResourceProjectNode] = Field(default_factory=list)


class ResourceWorkspaceNode(BaseModel):
    """A workspace with its repositories and their projects."""

    id: int
    workspace_name: str
    description: str | None = None
    repositories: list[ResourceRepositoryNode] = Field(default_factory=list)
