"""Redis-backed one-time codes sent by email (registration, password reset)."""

import hmac
from enum import StrEnum

from redis.asyncio import Redis

from app.core import AppException, ErrorCode
from app.core.security import generate_otp, hash_otp


class OtpPurpose(StrEnum):
    """What an OTP is for; each purpose has its own codes and cooldown."""

    REGISTRATION = "registration"
    PASSWORD_RESET = "password_reset"


class OtpStore:
    """Issues and checks OTPs, with a resend cooldown and an attempt limit.

    Each (purpose, email) pair has at most one live code, stored as a Redis
    hash holding the code's HMAC and the number of failed attempts.
    """

    def __init__(
        self,
        redis: Redis,
        resend_cooldown_seconds: int = 60,
        max_verify_attempts: int = 5,
    ) -> None:
        """Initializes the store.

        Args:
            redis (Redis): Async Redis client created with ``decode_responses=True``.
            resend_cooldown_seconds (int, optional): Minimum delay between two
                codes for the same purpose and email. Defaults to 60.
            max_verify_attempts (int, optional): Checks allowed per code before
                it is deleted. Defaults to 5.
        """
        self.redis = redis
        self.resend_cooldown_seconds = resend_cooldown_seconds
        self.max_verify_attempts = max_verify_attempts

    @staticmethod
    def _code_key(purpose: OtpPurpose, email: str) -> str:
        return f"otp:{purpose}:{email}"

    @staticmethod
    def _cooldown_key(purpose: OtpPurpose, email: str) -> str:
        return f"otp:{purpose}:cooldown:{email}"

    async def acquire_cooldown(self, purpose: OtpPurpose, email: str) -> None:
        """Starts the resend cooldown, or fails if it is still running.

        Args:
            purpose (OtpPurpose): What the code is for.
            email (str): Recipient email.

        Raises:
            AppException:
                ErrorCode.RATE_LIMIT_EXCEEDED: A code was requested less than
                    ``resend_cooldown_seconds`` ago.
        """
        key = self._cooldown_key(purpose, email)
        acquired = await self.redis.set(
            key, "1", ex=self.resend_cooldown_seconds, nx=True
        )
        if not acquired:
            retry_after = max(int(await self.redis.ttl(key)), 1)
            raise AppException(
                error_code=ErrorCode.RATE_LIMIT_EXCEEDED,
                message=f"Please wait {retry_after} seconds before requesting a new code.",
            )

    async def issue(self, purpose: OtpPurpose, email: str, ttl_seconds: int) -> str:
        """Creates a new code, replacing any previous one.

        Args:
            purpose (OtpPurpose): What the code is for.
            email (str): Recipient email.
            ttl_seconds (int): Code lifetime in seconds.

        Returns:
            str: The plain code, to send to the user.

        Raises:
            AppException:
                ErrorCode.RATE_LIMIT_EXCEEDED: The resend cooldown is running.
        """
        await self.acquire_cooldown(purpose, email)

        otp = generate_otp()
        key = self._code_key(purpose, email)
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.delete(key)
            pipe.hset(key, mapping={"code_hash": hash_otp(otp), "attempts": 0})
            pipe.expire(key, ttl_seconds)
            await pipe.execute()
        return otp

    async def verify(self, purpose: OtpPurpose, email: str, otp: str) -> None:
        """Checks a code without consuming it; call ``discard`` once it is used.

        Every check counts as an attempt; after ``max_verify_attempts`` the
        code is deleted and a new one must be requested.

        Args:
            purpose (OtpPurpose): What the code is for.
            email (str): Recipient email.
            otp (str): Code entered by the user.

        Raises:
            AppException:
                ErrorCode.CODE_EXPIRED: No live code, or too many failed attempts.
                ErrorCode.INVALID_CODE: The code does not match.
        """
        key = self._code_key(purpose, email)
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.hincrby(key, "attempts", 1)
            pipe.hget(key, "code_hash")
            attempts, code_hash = await pipe.execute()

        if code_hash is None:
            # The increment above created a stray hash without a TTL.
            await self.redis.delete(key)
            raise AppException(
                error_code=ErrorCode.CODE_EXPIRED,
                message="The code has expired or does not exist. Please request a new one.",
            )

        if int(attempts) > self.max_verify_attempts:
            await self.redis.delete(key)
            raise AppException(
                error_code=ErrorCode.CODE_EXPIRED,
                message="Too many failed attempts. Please request a new code.",
            )

        if not hmac.compare_digest(str(code_hash), hash_otp(otp)):
            raise AppException(
                error_code=ErrorCode.INVALID_CODE,
                message="Invalid code.",
            )

    async def discard(self, purpose: OtpPurpose, email: str) -> None:
        """Deletes the code once it has been used.

        Args:
            purpose (OtpPurpose): What the code is for.
            email (str): Recipient email.
        """
        await self.redis.delete(self._code_key(purpose, email))
