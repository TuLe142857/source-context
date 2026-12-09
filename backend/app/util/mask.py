"""Helpers that hide part of personal data before showing it to a client."""


def mask_email(email: str) -> str:
    """Masks the local part of an email address, keeping the domain.

    Up to half of the local part (at most 4 characters, at least 1) stays
    visible, e.g. ``username@gmail.com`` becomes ``user***@gmail.com`` and
    ``ab@gmail.com`` becomes ``a***@gmail.com``.

    Args:
        email (str): Email address.

    Returns:
        str: The masked address; ``***`` if there is no local part.
    """
    local, at, domain = email.rpartition("@")
    if not at:
        local, domain = email, ""
    if not local:
        return f"***@{domain}" if domain else "***"

    visible = max(1, min(4, len(local) // 2))
    masked = f"{local[:visible]}***"
    return f"{masked}@{domain}" if domain else masked
