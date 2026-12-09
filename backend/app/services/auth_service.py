import logging
from collections.abc import Callable
from typing import Any

from fastapi import BackgroundTasks
from fastapi.concurrency import run_in_threadpool
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import AppException, ErrorCode
from app.core.security import JWTService, hash_password, verify_password
from app.model.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    RegisterRequest,
    RegisterVerifyRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserLoginRequest,
)
from app.schemas.user import UserResponse
from app.util import mask_email

from .notification_service import NotificationService
from .otp_store import OtpPurpose, OtpStore
from .token_store import TokenStore

logger = logging.getLogger(__name__)

REGISTER_OTP_TTL_SECONDS = 5 * 60
PASSWORD_RESET_OTP_TTL_SECONDS = 10 * 60


class AuthService:
    def __init__(
        self,
        session: AsyncSession,
        redis: Redis,
        notification_service: NotificationService,
        jwt_service: JWTService,
    ) -> None:
        self.session = session
        self.redis = redis
        self.notification_service = notification_service
        self.jwt_service = jwt_service
        self.otp_store = OtpStore(redis)
        self.token_store = TokenStore(redis)

    @staticmethod
    async def _send(
        bg_tasks: BackgroundTasks | None,
        func: Callable[..., None],
        **kwargs: Any,
    ) -> None:
        """Sends a notification in the background, or now if there is no queue.

        Args:
            bg_tasks: Request background tasks; if None, sends in a thread now.
            func: Blocking notification method.
            **kwargs: Arguments for ``func``.
        """
        if bg_tasks is not None:
            bg_tasks.add_task(func, **kwargs)
        else:
            await run_in_threadpool(func, **kwargs)

    @staticmethod
    def _ensure_active(user: User) -> None:
        if user.is_active not in ("active", "true", True):
            raise AppException(
                error_code=ErrorCode.USER_INACTIVE,
                message="Inactive user account.",
            )

    async def _get_user_by_email(self, email: str) -> User | None:
        result = await self.session.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    async def _get_user_by_username_or_email(self, identifier: str) -> User | None:
        result = await self.session.execute(
            select(User).where(
                (User.username == identifier) | (User.email == identifier)
            )
        )
        return result.scalar_one_or_none()

    async def _issue_tokens(self, user: User, fresh: bool) -> TokenResponse:
        """Issues a new access/refresh token pair for a user.

        The refresh token is added to the allowlist; the access token needs no
        state until it is blacklisted.

        Args:
            user (User): Authenticated, active user.
            fresh (bool): Whether the user just proved their password.

        Returns:
            TokenResponse: Both tokens, their lifetimes and the user profile.
        """
        sub = str(user.id)
        access_token, _ = self.jwt_service.create_access_token(sub=sub, fresh=fresh)
        refresh_token, refresh_payload = self.jwt_service.create_refresh_token(sub=sub)
        await self.token_store.allow_refresh_token(
            refresh_payload.jti, user.id, ttl_seconds=refresh_payload.seconds_left
        )

        return TokenResponse(
            access_token=access_token,
            token_type="bearer",
            expires_in=self.jwt_service.access_token_expire_seconds,
            refresh_token=refresh_token,
            refresh_expires_in=self.jwt_service.refresh_token_expire_seconds,
            user=UserResponse.model_validate(user),
        )

    async def _send_registration_otp(
        self, email: str, bg_tasks: BackgroundTasks | None
    ) -> None:
        existing = await self._get_user_by_email(email)
        if existing is not None:
            raise AppException(
                error_code=ErrorCode.RESOURCE_ALREADY_EXISTS,
                message="A user with this email already exists.",
            )

        otp = await self.otp_store.issue(
            OtpPurpose.REGISTRATION, email, REGISTER_OTP_TTL_SECONDS
        )
        await self._send(
            bg_tasks,
            self.notification_service.send_registration_otp,
            to=email,
            otp=otp,
            expire_minutes=REGISTER_OTP_TTL_SECONDS // 60,
        )

    async def register_user(
        self, payload: RegisterRequest, bg_tasks: BackgroundTasks | None = None
    ) -> None:
        """Starts registration by emailing an OTP.

        Args:
            payload: payload contain email
            bg_tasks: BackgroundTasks instance use to send email. If None, send email in current thread

        Raises:
            AppException:
                ErrorCode.RESOURCE_ALREADY_EXISTS: Email already registered.
                ErrorCode.RATE_LIMIT_EXCEEDED: A code was sent less than a minute ago.
        """
        await self._send_registration_otp(payload.email, bg_tasks)

    async def resend_registration_otp(
        self, payload: RegisterRequest, bg_tasks: BackgroundTasks | None = None
    ) -> None:
        """Emails a new registration OTP, replacing the previous one.

        Args:
            payload: payload contain email
            bg_tasks: BackgroundTasks instance use to send email. If None, send email in current thread

        Raises:
            AppException:
                ErrorCode.RESOURCE_ALREADY_EXISTS: Email already registered.
                ErrorCode.RATE_LIMIT_EXCEEDED: A code was sent less than a minute ago.
        """
        await self._send_registration_otp(payload.email, bg_tasks)

    async def verify_registration_otp(
        self, payload: RegisterVerifyRequest
    ) -> TokenResponse:
        """Checks the registration OTP, creates the user and logs them in.

        Raises:
            AppException:
                ErrorCode.CODE_EXPIRED: No live code, or too many failed attempts.
                ErrorCode.INVALID_CODE: Wrong code.
                ErrorCode.BAD_REQUEST: Email or username already taken.
        """
        await self.otp_store.verify(OtpPurpose.REGISTRATION, payload.email, payload.otp)

        existing = await self.session.execute(
            select(User).where(
                (User.email == payload.email) | (User.username == payload.username)
            )
        )
        if existing.scalar_one_or_none() is not None:
            raise AppException(
                error_code=ErrorCode.BAD_REQUEST,
                message="A user with this email or username already exists.",
            )

        await self.otp_store.discard(OtpPurpose.REGISTRATION, payload.email)

        user = User(
            email=payload.email,
            username=payload.username,
            hashed_password=hash_password(payload.password),
            full_name=payload.full_name,
        )
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        return await self._issue_tokens(user, fresh=True)

    async def login_user(self, payload: UserLoginRequest) -> TokenResponse:
        user = await self._get_user_by_username_or_email(payload.username_or_email)

        if user is None or not verify_password(payload.password, user.hashed_password):
            raise AppException(
                error_code=ErrorCode.INVALID_CREDENTIALS,
                message="Incorrect username/email or password.",
            )

        self._ensure_active(user)
        return await self._issue_tokens(user, fresh=True)

    async def refresh_tokens(self, refresh_token: str) -> TokenResponse:
        """Exchanges a refresh token for a new token pair (rotation).

        Args:
            refresh_token (str): Encoded refresh JWT, from the body or cookie.

        Returns:
            TokenResponse: A new pair; the new access token is not fresh.

        Raises:
            AppException:
                ErrorCode.INVALID_REFRESH_TOKEN: Token invalid, expired, or not
                    on the allowlist (already used or logged out).
                ErrorCode.USER_INACTIVE: The user was deactivated.
        """
        invalid = AppException(
            error_code=ErrorCode.INVALID_REFRESH_TOKEN,
            message="Invalid or expired refresh token. Please log in again.",
        )

        try:
            payload = self.jwt_service.validate_refresh_token(refresh_token)
            user_id = payload.user_id
        except (AppException, ValueError) as exc:
            raise invalid from exc

        if not await self.token_store.consume_refresh_token(payload.jti, user_id):
            raise invalid

        user = await self.session.get(User, user_id)
        if user is None:
            raise invalid
        self._ensure_active(user)

        return await self._issue_tokens(user, fresh=False)

    async def logout(
        self, refresh_token: str | None = None, access_token: str | None = None
    ) -> None:
        """Ends one session: drops its refresh token from the allowlist and
        blacklists its access token.

        Idempotent: missing, invalid or expired tokens are ignored.

        Args:
            refresh_token (str | None, optional): The session's refresh token.
            access_token (str | None, optional): The session's access token.
        """
        if refresh_token is not None:
            try:
                refresh_payload = self.jwt_service.validate_refresh_token(refresh_token)
            except AppException:
                pass
            else:
                await self.token_store.revoke_refresh_token(refresh_payload.jti)

        if access_token is not None:
            try:
                access_payload = self.jwt_service.validate_access_token(access_token)
            except AppException:
                pass
            else:
                await self.token_store.blacklist_access_token(
                    access_payload.jti, ttl_seconds=access_payload.seconds_left
                )

    async def forgot_password(
        self, payload: ForgotPasswordRequest, bg_tasks: BackgroundTasks | None = None
    ) -> ForgotPasswordResponse:
        """Emails a password reset OTP to the account's email.

        An unknown email gets the same answer as a registered one (its masked
        form, and the same cooldown), so emails cannot be probed. An unknown
        username is reported, since there is no email to show for it.

        Args:
            payload: Username or email of the account.
            bg_tasks: BackgroundTasks instance use to send email. If None, send email in current thread

        Returns:
            ForgotPasswordResponse: Masked email the code was sent to.

        Raises:
            AppException:
                ErrorCode.RESOURCE_NOT_FOUND: No account with this username.
                ErrorCode.RATE_LIMIT_EXCEEDED: A code was requested for this
                    account (or email) less than a minute ago.
        """
        identifier = payload.username_or_email
        user = await self._get_user_by_username_or_email(identifier)

        if user is None:
            if "@" not in identifier:
                raise AppException(
                    error_code=ErrorCode.RESOURCE_NOT_FOUND,
                    message="No account found with this username.",
                )
            await self.otp_store.acquire_cooldown(OtpPurpose.PASSWORD_RESET, identifier)
            return ForgotPasswordResponse(masked_email=mask_email(identifier))

        response = ForgotPasswordResponse(masked_email=mask_email(user.email))
        if user.is_active not in ("active", "true", True):
            await self.otp_store.acquire_cooldown(OtpPurpose.PASSWORD_RESET, user.email)
            return response

        otp = await self.otp_store.issue(
            OtpPurpose.PASSWORD_RESET, user.email, PASSWORD_RESET_OTP_TTL_SECONDS
        )
        await self._send(
            bg_tasks,
            self.notification_service.send_password_reset_otp,
            to=user.email,
            otp=otp,
            expire_minutes=PASSWORD_RESET_OTP_TTL_SECONDS // 60,
        )
        return response

    async def reset_password(self, payload: ResetPasswordRequest) -> None:
        """Sets a new password with an emailed OTP.

        Existing sessions are not logged out; revoking every session of a
        user is not supported yet.

        Args:
            payload: Username or email of the account, the code and the new
                password.

        Raises:
            AppException:
                ErrorCode.CODE_EXPIRED: Unknown account, no live code, or too
                    many failed attempts.
                ErrorCode.INVALID_CODE: Wrong code.
        """
        user = await self._get_user_by_username_or_email(payload.username_or_email)
        if user is None:
            raise AppException(
                error_code=ErrorCode.CODE_EXPIRED,
                message="The code has expired or does not exist. Please request a new one.",
            )

        await self.otp_store.verify(OtpPurpose.PASSWORD_RESET, user.email, payload.otp)

        user.hashed_password = hash_password(payload.new_password)
        await self.session.commit()
        await self.otp_store.discard(OtpPurpose.PASSWORD_RESET, user.email)
        logger.info("Password reset for user %s", user.id)

    async def change_password(
        self, current_user: User, payload: ChangePasswordRequest
    ) -> None:
        """Changes the password of the current user.

        Existing sessions, including the caller's, stay logged in; revoking
        every session of a user is not supported yet.

        Raises:
            AppException:
                ErrorCode.INVALID_CREDENTIALS: Current password is wrong.
                ErrorCode.BAD_REQUEST: New password equals the current one.
        """
        if not verify_password(payload.current_password, current_user.hashed_password):
            raise AppException(
                error_code=ErrorCode.INVALID_CREDENTIALS,
                message="Current password is incorrect.",
            )
        if payload.new_password == payload.current_password:
            raise AppException(
                error_code=ErrorCode.BAD_REQUEST,
                message="New password must be different from the current password.",
            )

        current_user.hashed_password = hash_password(payload.new_password)
        await self.session.commit()
        logger.info("Password changed for user %s", current_user.id)

    async def get_me(self, current_user: User) -> UserResponse:
        return UserResponse.model_validate(current_user)
