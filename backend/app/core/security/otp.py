"""One-time numeric codes (OTP): generation and keyed hashing."""

import hashlib
import hmac
import secrets

from app.core.config import settings


def generate_otp(length: int = 6) -> str:
    """Generates a random numeric OTP code.

    Args:
        length (int, optional): Number of digits. Defaults to 6.

    Returns:
        str: Zero-padded numeric OTP string.
    """
    return f"{secrets.randbelow(10**length):0{length}d}"


def hash_otp(otp: str) -> str:
    """Computes a keyed HMAC-SHA256 of an OTP code for storage/lookup.

    The key is the application secret, so a leaked hash of a short numeric
    code cannot be reversed by hashing every possible code.

    Args:
        otp (str): Raw OTP string.

    Returns:
        str: Hexadecimal HMAC-SHA256 digest string.
    """
    return hmac.new(
        settings.security.secret_key.get_secret_value().encode("utf-8"),
        otp.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
