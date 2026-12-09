"""Security primitives: passwords, OTPs, Personal Access Tokens and JWTs.

- ``password``: bcrypt password hashing.
- ``otp``: one-time numeric codes and their keyed hashes.
- ``pat``: Personal Access Tokens for MCP agents.
- ``jwt_service``: JWT access and refresh tokens.

Not re-exported from ``app.core`` so that importing ``app.core`` for errors
and responses does not load bcrypt and PyJWT.
"""

from .jwt_service import JWTPayload, JWTService, TokenType
from .otp import generate_otp, hash_otp
from .password import hash_password, verify_password
from .pat import PAT_PREFIX, generate_raw_pat_token, hash_pat_token

__all__ = [
    "PAT_PREFIX",
    "JWTPayload",
    "JWTService",
    "TokenType",
    "generate_otp",
    "generate_raw_pat_token",
    "hash_otp",
    "hash_password",
    "hash_pat_token",
    "verify_password",
]
