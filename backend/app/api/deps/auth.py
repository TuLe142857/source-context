"""FastAPI authentication dependencies (JWT for users, PAT for MCP agents).

Users send a JWT access token either in the ``Authorization: Bearer`` header
(mobile, API clients) or in the access token cookie (web). The header wins when
both are present. MCP agents send a PAT (``sc_live_...``) in the header.
"""

from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps.infra import DBSession, RedisDep
from app.core import AppException, ErrorCode
from app.core.config import settings
from app.core.security import (
    PAT_PREFIX,
    JWTService,
    hash_pat_token,
)
from app.model.pat import PAT
from app.model.user import User
from app.services.token_store import TokenStore

security_bearer = HTTPBearer(auto_error=False)

AuthCredentials = Annotated[
    HTTPAuthorizationCredentials | None, Depends(security_bearer)
]
"""Bearer token from the ``Authorization`` header, if any."""

AccessTokenCookie = Annotated[
    str | None,
    Depends(
        APIKeyCookie(
            name=settings.security.access_cookie_name,
            auto_error=False,
            scheme_name="AccessTokenCookie",
        )
    ),
]
"""Access token from the web client's cookie, if any."""

RefreshTokenCookie = Annotated[
    str | None,
    Depends(
        APIKeyCookie(
            name=settings.security.refresh_cookie_name,
            auto_error=False,
            scheme_name="RefreshTokenCookie",
        )
    ),
]
"""Refresh token from the web client's cookie, if any."""


@lru_cache
def get_jwt_service() -> JWTService:
    """Builds the application's JWT service from settings.

    Returns:
        JWTService: Shared service instance.
    """
    security = settings.security
    return JWTService(
        secret_key=security.secret_key.get_secret_value(),
        algorithm=security.algorithm,
        access_token_expire_seconds=security.access_token_expire_minutes * 60,
        refresh_token_expire_seconds=security.refresh_token_expire_minutes * 60,
    )


JWTServiceDep = Annotated[JWTService, Depends(get_jwt_service)]


class CurrentUserProvider:
    type AUTH_METHOD = Literal["jwt", "pat"]

    def __init__(
        self,
        auth_methods: list[AUTH_METHOD] | tuple[AUTH_METHOD] = ("jwt",),
        required_not_none: bool = True,
    ) -> None:
        self.auth_methods = auth_methods
        self.required_not_none = required_not_none

    async def get_current_user_by_pat(
        self, db: AsyncSession, token: str
    ) -> User | None:
        if not token.startswith(PAT_PREFIX):
            return None

        hashed_key = hash_pat_token(token)
        result = await db.execute(
            select(PAT, User)
            .join(User, PAT.user_id == User.id)
            .where(
                PAT.hashed_token == hashed_key,
                PAT.is_revoked.is_(False),
            )
        )
        row = result.first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or revoked Personal Access Token.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        pat: PAT = row[0]
        user_model: User = row[1]

        now = datetime.now(UTC)
        if pat.expires_at is not None and pat.expires_at < now:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Personal Access Token has expired.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if user_model.is_active not in ("active", "true", True):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Inactive user account.",
            )

        # Update last used timestamp for the PAT token
        pat.last_used_at = now
        await db.commit()

        return user_model

    async def get_current_user_by_jwt(
        self, db: AsyncSession, redis: Redis, jwt_service: JWTService, token: str
    ) -> User:
        """Resolves the user of a JWT access token.

        Raises:
            AppException:
                ErrorCode.JWT_TOKEN_EXPIRED: The token has expired.
                ErrorCode.INVALID_JWT_TOKEN: Invalid token or not an access token.
                ErrorCode.JWT_TOKEN_REVOKED: Blacklisted (logout).
                ErrorCode.UNAUTHORIZED: The user no longer exists.
                ErrorCode.USER_INACTIVE: The user was deactivated.
        """
        payload = jwt_service.validate_access_token(token)
        try:
            user_id = payload.user_id
        except ValueError as exc:
            raise AppException(
                ErrorCode.INVALID_JWT_TOKEN, "Invalid JWT token."
            ) from exc

        if await TokenStore(redis).is_access_token_blacklisted(payload.jti):
            raise AppException(
                error_code=ErrorCode.JWT_TOKEN_REVOKED,
                message="This token has been revoked. Please log in again.",
            )

        user_obj = await db.get(User, user_id)
        if user_obj is None:
            raise AppException(
                error_code=ErrorCode.UNAUTHORIZED,
                message="User belonging to this token no longer exists.",
            )
        if user_obj.is_active not in ("active", "true", True):
            raise AppException(
                error_code=ErrorCode.USER_INACTIVE,
                message="Inactive user account.",
            )
        return user_obj

    async def __call__(
        self,
        db: DBSession,
        redis: RedisDep,
        jwt_service: JWTServiceDep,
        credentials: AuthCredentials,
        access_cookie: AccessTokenCookie,
    ) -> User | None:
        header_token = credentials.credentials if credentials is not None else None
        user_obj: User | None = None

        if header_token and header_token.startswith(PAT_PREFIX):
            if "pat" in self.auth_methods:
                user_obj = await self.get_current_user_by_pat(db, header_token)
        elif "jwt" in self.auth_methods:
            token = header_token or access_cookie
            if token:
                try:
                    user_obj = await self.get_current_user_by_jwt(
                        db, redis, jwt_service, token
                    )
                except AppException:
                    if self.required_not_none:
                        raise

        if (user_obj is None) and self.required_not_none:
            raise AppException(ErrorCode.UNAUTHORIZED)

        return user_obj


CurrentAgent = Annotated[User, Depends(CurrentUserProvider(auth_methods=["pat"]))]
"""Auth with PAT For MCP"""

CurrentAgentOrNone = Annotated[
    User, Depends(CurrentUserProvider(auth_methods=["pat"], required_not_none=False))
]
"""Auth(Optional) with PAT for MCP"""

CurrentUser = Annotated[User, Depends(CurrentUserProvider(auth_methods=["jwt"]))]
"""Auth with JWT for normal user"""

CurrentUserOrNone = Annotated[
    User, Depends(CurrentUserProvider(auth_methods=["jwt"], required_not_none=False))
]
"""Auth(Optional) with JWT for normal user"""
