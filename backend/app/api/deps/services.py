"""FastAPI dependency providers for application services."""

from typing import Annotated

from fastapi import Depends
from mypy_boto3_s3 import S3Client

from app.api.deps.auth import CurrentAgent, CurrentUser, JWTServiceDep
from app.api.deps.infra import CodeRetrieverDep, DBSession, RedisDep
from app.core.config import get_settings
from app.core.templating import get_template_renderer
from app.engine.graph.service import GraphService
from app.infra.s3 import get_s3_client
from app.integrations.mail import get_mail_client
from app.services.auth_service import AuthService
from app.services.general_service import GeneralService
from app.services.github_app_service import GitHubAppService
from app.services.indexing_service import IndexingService
from app.services.notification_service import NotificationService
from app.services.pat_service import PatService
from app.services.project_service import ProjectService
from app.services.repository_service import RepositoryService
from app.services.vector_service import VectorService
from app.services.workspace_service import WorkspaceService


def get_graph_service(
    s3_client: Annotated[S3Client, Depends(get_s3_client)],
) -> GraphService:
    return GraphService(s3_client)


GraphServiceDep = Annotated[GraphService, Depends(get_graph_service)]


def get_vector_service(
    code_retriever: CodeRetrieverDep,
    graph_service: GraphServiceDep,
    db: DBSession,
    current_agent: CurrentAgent,
) -> VectorService:
    return VectorService(
        retriever=code_retriever,
        graph_service=graph_service,
        db_session=db,
        current_agent=current_agent,
    )


VectorServiceDep = Annotated[VectorService, Depends(get_vector_service)]


def get_notification_service() -> NotificationService:
    return NotificationService(
        mail_client=get_mail_client(get_settings()),
        renderer=get_template_renderer(),
    )


NotificationServiceDep = Annotated[
    NotificationService, Depends(get_notification_service)
]


def get_auth_service(
    session: DBSession,
    redis: RedisDep,
    notification_service: NotificationServiceDep,
    jwt_service: JWTServiceDep,
) -> AuthService:
    return AuthService(
        session=session,
        redis=redis,
        notification_service=notification_service,
        jwt_service=jwt_service,
    )


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def get_pat_service(current_user: CurrentUser, session: DBSession) -> PatService:
    return PatService(session=session, current_user=current_user)


PatServiceDep = Annotated[PatService, Depends(get_pat_service)]


def get_workspace_service(
    current_user: CurrentUser, session: DBSession
) -> WorkspaceService:
    """Dependency provider for WorkspaceService.

    Args:
        current_user (CurrentUser): Authenticated user.
        session (DBSession): Async database session.

    Returns:
        WorkspaceService: Initialized WorkspaceService instance.
    """
    return WorkspaceService(session=session, current_user=current_user)


WorkspaceServiceDep = Annotated[WorkspaceService, Depends(get_workspace_service)]


def get_repository_service(
    current_user: CurrentUser, session: DBSession
) -> RepositoryService:
    return RepositoryService(session=session, current_user=current_user)


RepositoryServiceDep = Annotated[RepositoryService, Depends(get_repository_service)]


def get_project_service(
    current_user: CurrentUser, session: DBSession
) -> ProjectService:
    return ProjectService(session=session, current_user=current_user)


ProjectServiceDep = Annotated[ProjectService, Depends(get_project_service)]


def get_indexing_service(
    current_user: CurrentUser, session: DBSession
) -> IndexingService:
    return IndexingService(session=session, current_user=current_user)


IndexingServiceDep = Annotated[IndexingService, Depends(get_indexing_service)]


def get_general_service(
    current_agent: CurrentAgent, session: DBSession
) -> GeneralService:
    return GeneralService(session=session, current_agent=current_agent)


GeneralServiceDep = Annotated[GeneralService, Depends(get_general_service)]


def get_github_app_service(
    session: DBSession,
) -> GitHubAppService:
    """FastAPI dependency provider for GitHubAppService.

    Args:
        session (DBSession): Database session.

    Returns:
        GitHubAppService: Instantiated service.
    """
    return GitHubAppService(session=session)


GitHubAppServiceDep = Annotated[GitHubAppService, Depends(get_github_app_service)]
