"""Redis-backed revocation state for JWT access and refresh tokens.

Both tokens are signed JWTs (``app.core.security.jwt_service``); a valid signature only
proves a token is genuine. Whether it may still be used is decided here:

- Access tokens: **blacklist**. A token is usable unless its ``jti`` was
  blacklisted (logout). Access tokens are short-lived, so losing this list
  only lets a logged-out token live until it expires.
- Refresh tokens: **allowlist**. A token is usable only while its ``jti`` is
  stored, and a refresh consumes it (single use). Losing this list logs
  everyone out instead of reviving revoked tokens.
"""

from typing import ClassVar

from redis.asyncio import Redis


class TokenStore:
    """Reads and writes token revocation state in Redis."""

    ACCESS_BLACKLIST_KEY_PREFIX: ClassVar[str] = "auth:access_blacklist:"
    REFRESH_ALLOWLIST_KEY_PREFIX: ClassVar[str] = "auth:refresh_allowlist:"

    def __init__(self, redis: Redis) -> None:
        """Initializes the store.

        Args:
            redis (Redis): Async Redis client created with ``decode_responses=True``.
        """
        self.redis = redis

    async def is_access_token_blacklisted(self, jti: str) -> bool:
        """Checks whether an access token was blacklisted.

        Args:
            jti (str): The token's ``jti`` claim.

        Returns:
            bool: True if the token must be rejected.
        """
        return bool(await self.redis.exists(f"{self.ACCESS_BLACKLIST_KEY_PREFIX}{jti}"))

    async def blacklist_access_token(self, jti: str, ttl_seconds: int) -> None:
        """Blacklists one access token until it would have expired anyway.

        Args:
            jti (str): The token's ``jti`` claim.
            ttl_seconds (int): Seconds until the token expires.
        """
        if ttl_seconds > 0:
            await self.redis.set(
                f"{self.ACCESS_BLACKLIST_KEY_PREFIX}{jti}", "1", ex=ttl_seconds
            )

    async def allow_refresh_token(
        self, jti: str, user_id: int, ttl_seconds: int
    ) -> None:
        """Adds a newly issued refresh token to the allowlist.

        Args:
            jti (str): The token's ``jti`` claim.
            user_id (int): Owner of the token.
            ttl_seconds (int): Seconds until the token expires.
        """
        if ttl_seconds > 0:
            await self.redis.set(
                f"{self.REFRESH_ALLOWLIST_KEY_PREFIX}{jti}",
                str(user_id),
                ex=ttl_seconds,
            )

    async def consume_refresh_token(self, jti: str, user_id: int) -> bool:
        """Atomically takes a refresh token off the allowlist (single use).

        Args:
            jti (str): The token's ``jti`` claim.
            user_id (int): The token's subject.

        Returns:
            bool: True if the token was on the allowlist for this user and may
                be exchanged; False if it is unknown, expired, revoked or
                already used.
        """
        owner = await self.redis.getdel(f"{self.REFRESH_ALLOWLIST_KEY_PREFIX}{jti}")
        return owner is not None and int(owner) == user_id

    async def revoke_refresh_token(self, jti: str) -> None:
        """Removes a refresh token from the allowlist (logout).

        Args:
            jti (str): The token's ``jti`` claim.
        """
        await self.redis.delete(f"{self.REFRESH_ALLOWLIST_KEY_PREFIX}{jti}")
