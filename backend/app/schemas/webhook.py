"""Pydantic schemas for GitHub App Webhooks and Installation status."""

from pydantic import BaseModel


class GitHubStatusResponse(BaseModel):
    """Schema representing current user's GitHub App connection status."""

    is_connected: bool
    github_installation_id: int | None = None
    github_username: str | None = None
    manage_url: str | None = None


class GitHubInstallationInfoResponse(BaseModel):
    """GitHub App the backend is configured with, and where to install it."""

    app_id: str
    app_name: str
    installation_url: str


class GitHubWebhookResponse(BaseModel):
    """Schema for generic webhook response payload."""

    status: str
    message: str | None = None
    reason: str | None = None
    repositories_updated: int | None = None
    jobs_triggered: int | None = None


class GitHubLinkInstallationRequest(BaseModel):
    """Schema for linking a GitHub App installation ID to the current user."""

    installation_id: int
    workspace_id: int | None = None
