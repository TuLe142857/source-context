"""Service for GitHub App webhooks, OAuth callbacks, and installation lifecycle."""

import hashlib
import hmac
import json
import logging
from typing import Any
from urllib.parse import quote, unquote, urlencode

from redis.exceptions import RedisError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.error_code import ErrorCode
from app.core.exceptions import AppException
from app.infra.redis import get_redis_async_client
from app.model.repository import Repository
from app.model.user import User
from app.model.workspace import Workspace
from app.repository_manager.exceptions import InvalidGitHubUrlError
from app.repository_manager.github_url import normalize_git_url
from app.schemas.webhook import (
    GitHubInstallationInfoResponse,
    GitHubStatusResponse,
    GitHubWebhookResponse,
)
from app.services.access_control import assert_workspace_access
from app.services.indexing_service import (
    IndexingRejectedError,
    enqueue_repository_index,
)

logger = logging.getLogger(__name__)


class GitHubAppService:
    """Service handling GitHub App webhooks, installations, and connection states."""

    def __init__(
        self,
        session: AsyncSession,
    ) -> None:
        """Initializes the GitHubAppService.

        Args:
            session (AsyncSession): Database session.
        """
        self.session = session

    @staticmethod
    def verify_signature(payload: bytes, signature: str | None) -> bool:
        """Verifies HMAC SHA256 signature against configured webhook secret.

        Args:
            payload (bytes): Raw request body.
            signature (str | None): Signature header from X-Hub-Signature-256.

        Returns:
            bool: True if signature matches, False otherwise.
        """
        if not signature or not settings.github.webhook_secret:
            return False
        secret = settings.github.webhook_secret.get_secret_value().encode("utf-8")
        computed = "sha256=" + hmac.new(secret, payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(computed, signature)

    async def resolve_state_to_user_and_workspace(
        self, state: str | None
    ) -> tuple[int | None, int | None]:
        """Parses state string to resolve user_id and workspace_id.

        Supports JSON format, delimited format (user_X_ws_Y or X:Y), or simple numeric ID.

        Args:
            state (str | None): The state query param passed during installation.

        Returns:
            tuple[int | None, int | None]: Resolved (user_id, workspace_id).
        """
        if not state:
            return None, None

        decoded = unquote(state).strip()

        # 1. Try parsing JSON format: {"user_id": 1, "workspace_id": 2}
        if decoded.startswith("{") and decoded.endswith("}"):
            try:
                data = json.loads(decoded)
                user_id = data.get("user_id")
                workspace_id = data.get("workspace_id")
                return (
                    int(user_id) if user_id is not None else None,
                    int(workspace_id) if workspace_id is not None else None,
                )
            except (json.JSONDecodeError, ValueError, TypeError):
                pass

        # 2. Try parsing delimited string: user_1_ws_2 or 1:2
        if ":" in decoded:
            parts = decoded.split(":")
            try:
                return int(parts[0]), int(parts[1])
            except (ValueError, IndexError):
                pass

        if "_ws_" in decoded:
            try:
                u_part, ws_part = decoded.split("_ws_")
                user_id = int(u_part.replace("user_", ""))
                workspace_id = int(ws_part)
                return user_id, workspace_id
            except (ValueError, IndexError):
                pass

        # 3. Simple integer: check whether it matches User.id or Workspace.id
        try:
            val = int(decoded)
        except ValueError:
            return None, None

        user_stmt = select(User.id).where(User.id == val)
        user_res = await self.session.execute(user_stmt)
        if user_res.scalar_one_or_none() is not None:
            return val, None

        ws_stmt = select(Workspace).where(Workspace.id == val)
        ws_res = await self.session.execute(ws_stmt)
        workspace = ws_res.scalar_one_or_none()
        if workspace is not None:
            return workspace.owner_id, workspace.id

        return val, None

    async def handle_webhook(
        self, event: str | None, payload: dict[str, Any]
    ) -> GitHubWebhookResponse:
        """Processes incoming GitHub webhook events.

        Handles push events and installation lifecycle events. Repositories are
        never added automatically: users add them to a workspace manually.

        Args:
            event (str | None): Event name from X-GitHub-Event header.
            payload (dict[str, Any]): Parsed JSON payload from webhook request.

        Returns:
            GitHubWebhookResponse: Result of webhook handling.
        """
        logger.info("Handling GitHub webhook event: %s", event)

        if event == "push":
            return await self._handle_push(payload)

        action = payload.get("action")
        installation_id = payload.get("installation", {}).get("id")

        if not installation_id:
            logger.warning("Webhook payload missing installation.id")
            return GitHubWebhookResponse(status="ignored", reason="no installation_id")

        if event == "installation" and action == "deleted":
            user_stmt = select(User).where(
                User.github_installation_id == installation_id
            )
            user_res = await self.session.execute(user_stmt)
            user = user_res.scalar_one_or_none()
            if user:
                user.github_installation_id = None
                user.github_username = None
                await self.session.commit()
                logger.info(
                    "Unlinked GitHub installation %s from user %s",
                    installation_id,
                    user.id,
                )
            return GitHubWebhookResponse(status="ok", message="installation unlinked")

        if event not in ("installation", "installation_repositories"):
            return GitHubWebhookResponse(
                status="ignored",
                reason=f"unhandled event/action: {event}/{action}",
            )

        # Repositories are never added automatically: users add them to a
        # workspace themselves. Only the GitHub account name is recorded.
        account = payload.get("installation", {}).get("account", {})
        gh_username = account.get("login") or payload.get("sender", {}).get("login")

        try:
            redis_client = get_redis_async_client()
            cache_data = json.dumps({"username": gh_username})
            await redis_client.setex(
                f"github_installation:{installation_id}", 3600, cache_data
            )
        except (RedisError, ConnectionError) as exc:
            logger.debug("Could not cache installation info in Redis: %s", exc)

        user_stmt = select(User).where(User.github_installation_id == installation_id)
        user_res = await self.session.execute(user_stmt)
        user = user_res.scalar_one_or_none()

        if not user:
            logger.info(
                "Installation %s received for pending user setup (cached account: %s)",
                installation_id,
                gh_username,
            )
            return GitHubWebhookResponse(
                status="ok",
                reason=(
                    f"installation cached; pending callback for installation_id {installation_id}"
                ),
            )

        if gh_username and user.github_username != gh_username:
            user.github_username = gh_username
            await self.session.commit()

        return GitHubWebhookResponse(status="ok", message="installation recorded")

    async def _handle_push(self, payload: dict[str, Any]) -> GitHubWebhookResponse:
        """Moves ``head_commit_sha`` of every tracked copy of the pushed branch.

        Every workspace tracking the branch has its own repository row; all of
        them are updated, and those with ``auto_index`` start indexing the new head.

        Args:
            payload (dict[str, Any]): Parsed ``push`` event payload.

        Returns:
            GitHubWebhookResponse: Number of repositories updated and jobs started.
        """
        ref = payload.get("ref", "")
        if not ref.startswith("refs/heads/"):
            return GitHubWebhookResponse(status="ignored", reason="not a branch push")

        branch_name = ref[len("refs/heads/") :]
        repository = payload.get("repository", {})
        repo_url = repository.get("html_url") or repository.get("clone_url")
        new_commit_sha = payload.get("after")

        if not repo_url or not new_commit_sha:
            return GitHubWebhookResponse(
                status="ignored",
                reason="missing repository details or commit hash",
            )
        if payload.get("deleted") or set(new_commit_sha) == {"0"}:
            return GitHubWebhookResponse(status="ignored", reason="branch deleted")

        try:
            git_url = normalize_git_url(repo_url)
        except InvalidGitHubUrlError:
            return GitHubWebhookResponse(
                status="ignored", reason="unsupported repository url"
            )

        result = await self.session.execute(
            update(Repository)
            .where(
                Repository.git_url == git_url,
                Repository.branch_name == branch_name,
                Repository.head_commit_sha != new_commit_sha,
            )
            .values(head_commit_sha=new_commit_sha)
            .returning(Repository.id)
            .execution_options(synchronize_session=False)
        )
        updated_ids = list(result.scalars())
        await self.session.commit()

        jobs_triggered = 0
        if updated_ids:
            auto_index_repos = list(
                await self.session.scalars(
                    select(Repository)
                    .where(
                        Repository.id.in_(updated_ids),
                        Repository.auto_index.is_(True),
                    )
                    .execution_options(populate_existing=True)
                )
            )
            for repo in auto_index_repos:
                try:
                    await enqueue_repository_index(self.session, repo)
                    jobs_triggered += 1
                except IndexingRejectedError as exc:
                    # A running job picks the new head up when it ends.
                    logger.info(
                        "Push on repo_id=%d not indexed now: %s", repo.id, exc.reason
                    )

        return GitHubWebhookResponse(
            status="ok",
            repositories_updated=len(updated_ids),
            jobs_triggered=jobs_triggered,
        )

    async def complete_installation(
        self,
        installation_id: int | None,
        state: str | None,
    ) -> str:
        """Handles GitHub App installation completion callback.

        Associates the installation with the SaaS user. Repositories are not added:
        the user adds them to a workspace manually.

        Args:
            installation_id (int | None): The GitHub App installation ID.
            state (str | None): State query parameter passed to GitHub.

        Returns:
            str: Frontend redirect destination URL.

        Raises:
            AppException: If parameters are missing, invalid, or user is not found.
        """
        if not installation_id:
            raise AppException(
                error_code=ErrorCode.BAD_REQUEST,
                message="Missing installation_id",
            )

        user: User | None = None
        user_id: int | None = None
        workspace_id: int | None = None

        if state:
            user_id, workspace_id = await self.resolve_state_to_user_and_workspace(
                state
            )
            if user_id:
                user_stmt = select(User).where(User.id == user_id)
                user_res = await self.session.execute(user_stmt)
                user = user_res.scalar_one_or_none()

        if not user:
            # Check if this installation_id already belongs to an existing user
            existing_stmt = select(User).where(
                User.github_installation_id == installation_id
            )
            existing_res = await self.session.execute(existing_stmt)
            user = existing_res.scalar_one_or_none()

        if not user:
            # The installation is not yet linked and state is absent or unresolved.
            # Instead of crashing with a 400 JSON error on the user's browser,
            # redirect to the frontend with pending_installation_id so the logged-in user can link it.
            logger.info(
                "Missing or unresolved state for installation %s; redirecting to frontend with pending_installation_id",
                installation_id,
            )
            return f"{settings.frontend_url}/workspaces?pending_installation_id={installation_id}"

        # Clear installation_id from any other user that previously used it
        clear_stmt = select(User).where(
            User.github_installation_id == installation_id,
            User.id != user.id,
        )
        clear_res = await self.session.execute(clear_stmt)
        for other_user in clear_res.scalars().all():
            other_user.github_installation_id = None
            other_user.github_username = None

        user.github_installation_id = installation_id

        # Check Redis cache for early webhook delivery
        try:
            redis_client = get_redis_async_client()
            cached_str = await redis_client.get(
                f"github_installation:{installation_id}"
            )
            if cached_str:
                cached_data = json.loads(cached_str)
                gh_username = cached_data.get("username")
                if gh_username:
                    user.github_username = gh_username
        except (RedisError, ConnectionError, json.JSONDecodeError) as exc:
            logger.debug("Redis lookup for cached installation failed: %s", exc)

        await self.session.commit()

        if workspace_id:
            return f"{settings.frontend_url}/workspaces/{workspace_id}?github_connected=true"
        return f"{settings.frontend_url}/workspaces?github_connected=true"

    async def get_installation_info(
        self, user: User, workspace_id: int | None = None
    ) -> GitHubInstallationInfoResponse:
        """Returns the configured GitHub App and the URL to install it for ``user``.

        The URL carries the ``state`` that the installation callback reads to link
        the installation to ``user`` and redirect back to ``workspace_id``.

        Args:
            user (User): Authenticated user who will install the App.
            workspace_id (int | None, optional): Workspace to return to after the
                installation. Defaults to None (workspace list).

        Returns:
            GitHubInstallationInfoResponse: App id, App name and installation URL.

        Raises:
            AppException: If ``workspace_id`` is given and not accessible to ``user``.
        """
        if workspace_id is not None:
            await assert_workspace_access(self.session, user, workspace_id)

        app_name = settings.github.app_name
        state = json.dumps(
            {"user_id": user.id, "workspace_id": workspace_id}, separators=(",", ":")
        )
        installation_url = (
            f"https://github.com/apps/{quote(app_name, safe='')}/installations/new?"
            + urlencode({"state": state})
        )
        return GitHubInstallationInfoResponse(
            app_id=settings.github.app_id,
            app_name=app_name,
            installation_url=installation_url,
        )

    def get_status(self, user: User) -> GitHubStatusResponse:
        """Retrieves GitHub App installation status for the specified user.

        Args:
            user (User): Target user entity.

        Returns:
            GitHubStatusResponse: Status indicating connection state and installation metadata.
        """
        is_connected = user.github_installation_id is not None
        manage_url = (
            f"https://github.com/settings/installations/{user.github_installation_id}"
            if is_connected
            else None
        )
        return GitHubStatusResponse(
            is_connected=is_connected,
            github_installation_id=user.github_installation_id,
            github_username=user.github_username,
            manage_url=manage_url,
        )

    async def unlink_installation(self, user: User) -> GitHubStatusResponse:
        """Unlinks GitHub App installation from the specified user.

        Args:
            user (User): Target user entity.

        Returns:
            GitHubStatusResponse: Updated disconnected status.
        """
        user.github_installation_id = None
        user.github_username = None
        await self.session.commit()

        return GitHubStatusResponse(
            is_connected=False,
            github_installation_id=None,
            github_username=None,
            manage_url=None,
        )

    async def link_installation(
        self,
        user: User,
        installation_id: int,
        workspace_id: int | None = None,
    ) -> GitHubStatusResponse:
        """Links a GitHub App installation directly to an authenticated user.

        Args:
            user (User): The authenticated user.
            installation_id (int): GitHub App installation ID.
            workspace_id (int | None, optional): Unused; kept for API compatibility.

        Returns:
            GitHubStatusResponse: Updated status.
        """
        # Clear installation_id from any other user that previously used it
        clear_stmt = select(User).where(
            User.github_installation_id == installation_id,
            User.id != user.id,
        )
        clear_res = await self.session.execute(clear_stmt)
        for other_user in clear_res.scalars().all():
            other_user.github_installation_id = None
            other_user.github_username = None

        user.github_installation_id = installation_id

        # Check Redis cache for early webhook delivery
        try:
            redis_client = get_redis_async_client()
            cached_str = await redis_client.get(
                f"github_installation:{installation_id}"
            )
            if cached_str:
                cached_data = json.loads(cached_str)
                gh_username = cached_data.get("username")
                if gh_username:
                    user.github_username = gh_username
        except (RedisError, ConnectionError, json.JSONDecodeError) as exc:
            logger.debug("Redis lookup for cached installation failed: %s", exc)

        await self.session.commit()
        return self.get_status(user)
