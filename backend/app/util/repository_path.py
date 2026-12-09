"""Local directory of a cloned repository branch."""

from pathlib import Path

from app.core.config import settings


def repository_source_path(repo_id: int) -> Path:
    """Return the local directory a repository branch is cloned into.

    Args:
        repo_id (int): Repository ID.

    Returns:
        Path: ``<repository_workspace_root>/repo_<repo_id>``; the root is created if
            missing, falling back to ``<project>/workspace-repositories``.
    """
    root_path = Path(settings.git.repository_workspace_root).expanduser()
    try:
        root_path.mkdir(parents=True, exist_ok=True)
    except (PermissionError, OSError):
        root_path = Path(__file__).resolve().parents[3] / "workspace-repositories"
        root_path.mkdir(parents=True, exist_ok=True)
    return root_path / f"repo_{repo_id}"
