"""FastAPI dependencies, grouped in one place.

- ``infra``: database session, Redis, Qdrant retriever.
- ``auth``: current user (JWT) and current agent (PAT).
- ``services``: providers that build application services.
"""

from app.api.deps.auth import (
    AuthCredentials,
    CurrentAgent,
    CurrentAgentOrNone,
    CurrentUser,
    CurrentUserOrNone,
    CurrentUserProvider,
    security_bearer,
)
from app.api.deps.infra import (
    CodeRetrieverDep,
    DBSession,
    RedisDep,
    get_db,
    get_vector_retriever,
)
from app.api.deps.services import (
    AuthServiceDep,
    BranchServiceDep,
    GeneralServiceDep,
    GitHubAppServiceDep,
    GraphServiceDep,
    IndexingServiceDep,
    NotificationServiceDep,
    PatServiceDep,
    VectorServiceDep,
    WorkspaceServiceDep,
    get_auth_service,
    get_branch_service,
    get_general_service,
    get_github_app_service,
    get_graph_service,
    get_indexing_service,
    get_notification_service,
    get_pat_service,
    get_vector_service,
    get_workspace_service,
)

__all__ = [
    "AuthCredentials",
    "AuthServiceDep",
    "BranchServiceDep",
    "CodeRetrieverDep",
    "CurrentAgent",
    "CurrentAgentOrNone",
    "CurrentUser",
    "CurrentUserOrNone",
    "CurrentUserProvider",
    "DBSession",
    "GeneralServiceDep",
    "GitHubAppServiceDep",
    "GraphServiceDep",
    "IndexingServiceDep",
    "NotificationServiceDep",
    "PatServiceDep",
    "RedisDep",
    "VectorServiceDep",
    "WorkspaceServiceDep",
    "get_auth_service",
    "get_branch_service",
    "get_db",
    "get_general_service",
    "get_github_app_service",
    "get_graph_service",
    "get_indexing_service",
    "get_notification_service",
    "get_pat_service",
    "get_vector_retriever",
    "get_vector_service",
    "get_workspace_service",
    "security_bearer",
]
