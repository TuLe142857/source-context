"""JWT access and refresh tokens: typed payload, signing and validation.

This module only signs and checks tokens. Whether a token was revoked
(access token blacklist, refresh token allowlist) is kept in Redis by
``app.services.token_store.TokenStore``.
"""

import dataclasses
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar, Literal
import uuid

import jwt

from app.core.error_code import ErrorCode
from app.core.exceptions import AppException

type TokenType = Literal["access", "refresh"]


@dataclasses.dataclass(frozen=True)
class JWTPayload:
    """Claims of an access or refresh token.

    Attributes:
        sub (str): Subject: the user id.
        token_type (TokenType): ``"access"`` or ``"refresh"``.
        fresh (bool): True only for access tokens issued right after the user
            proved their password (login, registration, password change), not
            for those issued by a refresh.
        iat (int): Issued-at, Unix seconds.
        exp (int): Expiry, Unix seconds.
        jti (str): Unique token id, used to blacklist or allowlist it.
        claim (dict[str, Any]): Extra, non-reserved claims.
    """

    RESERVED_KEYS: ClassVar[tuple[str, ...]] = (
        "sub",
        "token_type",
        "fresh",
        "iat",
        "exp",
        "jti",
    )

    sub: str
    token_type: TokenType
    fresh: bool
    iat: int
    exp: int
    jti: str = dataclasses.field(default_factory=lambda: uuid.uuid4().hex)
    claim: dict[str, Any] = dataclasses.field(default_factory=dict)

    def __post_init__(self) -> None:
        """Validates the token type and that ``claim`` overrides no reserved key.

        Raises:
            ValueError: Unknown token type or a reserved key in ``claim``.
        """
        if self.token_type not in ("access", "refresh"):
            raise ValueError(
                f"Invalid token_type '{self.token_type}'. Expected 'access' or 'refresh'."
            )
        for key in self.claim:
            if key in self.RESERVED_KEYS:
                raise ValueError(f"Claim key '{key}' is reserved.")

    @property
    def user_id(self) -> int:
        """The subject as a user id.

        Raises:
            ValueError: The subject is not an integer.
        """
        return int(self.sub)

    @property
    def seconds_left(self) -> int:
        """Seconds until the token expires; 0 or less once it has expired."""
        return self.exp - int(datetime.now(UTC).timestamp())

    def to_dict(self) -> dict[str, Any]:
        """Builds the claim set to encode.

        Returns:
            dict[str, Any]: Extra claims plus the reserved claims.
        """
        data = dict(self.claim)
        for key in self.RESERVED_KEYS:
            data[key] = getattr(self, key)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JWTPayload":
        """Builds a payload from decoded claims.

        Args:
            data (dict[str, Any]): Decoded JWT claims.

        Returns:
            JWTPayload: The typed payload.

        Raises:
            ValueError: A reserved claim is missing or has the wrong type.
        """
        missing = [key for key in cls.RESERVED_KEYS if key not in data]
        if missing:
            raise ValueError(f"Missing required claims: {', '.join(missing)}")

        sub, fresh, jti = data["sub"], data["fresh"], data["jti"]
        numbers = [data[key] for key in ("iat", "exp")]
        if (
            not isinstance(sub, str)
            or not isinstance(fresh, bool)
            or not isinstance(jti, str)
            or not all(isinstance(n, int) and not isinstance(n, bool) for n in numbers)
        ):
            raise ValueError("A reserved claim has the wrong type.")

        return cls(
            sub=sub,
            token_type=data["token_type"],
            fresh=fresh,
            iat=data["iat"],
            exp=data["exp"],
            jti=jti,
            claim={k: v for k, v in data.items() if k not in cls.RESERVED_KEYS},
        )


class JWTService:
    """Signs and validates access and refresh tokens."""

    def __init__(
        self,
        secret_key: str,
        algorithm: str = "HS256",
        access_token_expire_seconds: int = 15 * 60,
        refresh_token_expire_seconds: int = 7 * 24 * 60 * 60,
    ) -> None:
        """Initializes the service.

        Args:
            secret_key (str): Signing key.
            algorithm (str, optional): JWT algorithm. Defaults to "HS256".
            access_token_expire_seconds (int, optional): Access token lifetime.
                Defaults to 15 minutes.
            refresh_token_expire_seconds (int, optional): Refresh token lifetime.
                Defaults to 7 days.
        """
        self.secret_key = secret_key
        self.algorithm = algorithm
        self.access_token_expire_seconds = access_token_expire_seconds
        self.refresh_token_expire_seconds = refresh_token_expire_seconds

    def encode(self, payload: JWTPayload) -> str:
        """Signs a payload.

        Args:
            payload (JWTPayload): Claims to sign.

        Returns:
            str: The encoded JWT.
        """
        return jwt.encode(payload.to_dict(), self.secret_key, algorithm=self.algorithm)

    def decode(self, token: str) -> JWTPayload:
        """Checks a token's signature and expiry and parses its claims.

        Args:
            token (str): Encoded JWT.

        Returns:
            JWTPayload: The token's claims.

        Raises:
            AppException:
                ErrorCode.JWT_TOKEN_EXPIRED: The token has expired.
                ErrorCode.INVALID_JWT_TOKEN: Bad signature, malformed token or
                    missing claims.
        """
        try:
            data = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.algorithm],
                options={"require": ["exp", "iat", "sub"]},
            )
            return JWTPayload.from_dict(data)
        except jwt.ExpiredSignatureError as exc:
            raise AppException(
                ErrorCode.JWT_TOKEN_EXPIRED, "JWT token has expired."
            ) from exc
        except (jwt.InvalidTokenError, ValueError) as exc:
            raise AppException(
                ErrorCode.INVALID_JWT_TOKEN, "Invalid JWT token."
            ) from exc

    def _create(
        self,
        token_type: TokenType,
        sub: str,
        fresh: bool,
        lifetime_seconds: int,
        claim: dict[str, Any] | None,
    ) -> tuple[str, JWTPayload]:
        now = datetime.now(UTC)
        payload = JWTPayload(
            sub=sub,
            token_type=token_type,
            fresh=fresh,
            iat=int(now.timestamp()),
            exp=int((now + timedelta(seconds=lifetime_seconds)).timestamp()),
            claim=claim or {},
        )
        return self.encode(payload), payload

    def create_access_token(
        self,
        sub: str,
        fresh: bool = False,
        claim: dict[str, Any] | None = None,
    ) -> tuple[str, JWTPayload]:
        """Issues an access token.

        Args:
            sub (str): User id.
            fresh (bool, optional): Whether the user just proved their
                password. Defaults to False.
            claim (dict[str, Any] | None, optional): Extra claims. Defaults to None.

        Returns:
            tuple[str, JWTPayload]: The encoded token and its claims.
        """
        return self._create(
            "access", sub, fresh, self.access_token_expire_seconds, claim
        )

    def create_refresh_token(
        self,
        sub: str,
        claim: dict[str, Any] | None = None,
    ) -> tuple[str, JWTPayload]:
        """Issues a refresh token.

        Args:
            sub (str): User id.
            claim (dict[str, Any] | None, optional): Extra claims. Defaults to None.

        Returns:
            tuple[str, JWTPayload]: The encoded token and its claims.
        """
        return self._create(
            "refresh", sub, False, self.refresh_token_expire_seconds, claim
        )

    def validate_access_token(
        self, token: str, require_fresh: bool = False
    ) -> JWTPayload:
        """Decodes a token and checks that it is a (fresh) access token.

        Args:
            token (str): Encoded JWT.
            require_fresh (bool, optional): Reject tokens issued by a refresh.
                Defaults to False.

        Returns:
            JWTPayload: The token's claims.

        Raises:
            AppException:
                ErrorCode.JWT_TOKEN_EXPIRED: The token has expired.
                ErrorCode.INVALID_JWT_TOKEN: Invalid token, or not an access token.
                ErrorCode.JWT_TOKEN_NOT_FRESH: ``require_fresh`` and the token
                    is not fresh.
        """
        payload = self.decode(token)
        if payload.token_type != "access":
            raise AppException(
                ErrorCode.INVALID_JWT_TOKEN, "An access token is required."
            )
        if require_fresh and not payload.fresh:
            raise AppException(
                ErrorCode.JWT_TOKEN_NOT_FRESH, "A fresh access token is required."
            )
        return payload

    def validate_refresh_token(self, token: str) -> JWTPayload:
        """Decodes a token and checks that it is a refresh token.

        Args:
            token (str): Encoded JWT.

        Returns:
            JWTPayload: The token's claims.

        Raises:
            AppException:
                ErrorCode.JWT_TOKEN_EXPIRED: The token has expired.
                ErrorCode.INVALID_JWT_TOKEN: Invalid token, or not a refresh token.
        """
        payload = self.decode(token)
        if payload.token_type != "refresh":
            raise AppException(
                ErrorCode.INVALID_JWT_TOKEN, "A refresh token is required."
            )
        return payload
