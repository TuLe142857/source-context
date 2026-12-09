"""Normalization of project paths stored in ``projects.path``."""

from pathlib import PurePosixPath


def normalize_project_path(path: str) -> str:
    """Return the canonical project path, relative to the repository root.

    The repository root is ``""``; a sub-directory has no leading slash and one
    trailing slash, e.g. ``"backend/"`` or ``"apps/web/"``.

    Examples:
        >>> [normalize_project_path(p) for p in ["", ".", "./", "/"]]
        ['', '', '', '']
        >>> [normalize_project_path(p) for p in ["/backend", "./backend", "backend//"]]
        ['backend/', 'backend/', 'backend/']

    Args:
        path (str): User supplied path.

    Returns:
        str: Normalized path.

    Raises:
        ValueError: If the path contains ``..`` or a backslash.
    """
    raw = path.strip()
    if "\\" in raw:
        raise ValueError("Project path must use '/' as separator.")

    parts = [part for part in PurePosixPath(raw).parts if part not in ("/", ".")]
    if ".." in parts:
        raise ValueError("Project path must stay inside the repository.")

    return "".join(f"{part}/" for part in parts)
