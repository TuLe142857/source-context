import json
import os
from typing import Any, NoReturn

import typer


def to_host_path(path: str) -> str:
    """
    Absolute form of ``path`` used as a key of ``Settings.path_mappings``: ``~`` expanded, ``..`` and trailing slash
    removed, symlinks kept (it must match the path the agent sends, which is usually not symlink-resolved).
    """
    return os.path.abspath(os.path.expanduser(path))


def echo_json(data: Any) -> None:
    typer.echo(json.dumps(data, indent=2, ensure_ascii=False))


def fail(message: str) -> NoReturn:
    """Print ``message`` to stderr and exit with code 1."""
    typer.echo(message, err=True)
    raise typer.Exit(1)
