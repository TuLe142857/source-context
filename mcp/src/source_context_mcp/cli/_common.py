import json
from typing import Any, NoReturn

import typer


def echo_json(data: Any) -> None:
    typer.echo(json.dumps(data, indent=2, ensure_ascii=False))


def fail(message: str) -> NoReturn:
    """Print ``message`` to stderr and exit with code 1."""
    typer.echo(message, err=True)
    raise typer.Exit(1)
