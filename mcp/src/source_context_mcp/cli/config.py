from typing import Annotated, Literal

import typer
from pydantic import SecretStr

from source_context_mcp.core.settings import CONFIG_FILE, Settings, get_settings, write_settings

from ._common import fail

cmd = typer.Typer(
    name="config", help="Read and write the connection settings (server URL, token).", no_args_is_help=True
)

_ConfigKey = Literal["server-url", "token"]


@cmd.command("set", help="Set a setting.")
def set_value(
    key: Annotated[_ConfigKey, typer.Argument(help="Setting to change.")],
    value: Annotated[
        str | None,
        typer.Argument(
            help="New value. Omit it to be prompted (the token prompt is hidden and stays out of shell history)."
        ),
    ] = None,
) -> None:
    settings = get_settings()

    if key == "token":
        if value is None:
            value = typer.prompt("Token", hide_input=True)
        if not value.strip():
            fail("token cannot be empty")
        settings = settings.model_copy(update={"token": SecretStr(value.strip())})
    else:
        if value is None:
            value = typer.prompt("Server URL")
        if not value.strip():
            fail("server-url cannot be empty")
        settings = settings.model_copy(update={"server_url": value.strip()})

    write_settings(settings)
    typer.echo(f"Saved {key} to {CONFIG_FILE}")


@cmd.command("get", help="Print a setting. The token is masked.")
def get_value(key: Annotated[_ConfigKey, typer.Argument(help="Setting to read.")]) -> None:
    settings = get_settings()

    if key == "token":
        # SecretStr prints as '**********'
        typer.echo("(not set)" if settings.token is None else settings.token)
    else:
        typer.echo(settings.server_url)


@cmd.command("unset", help="Reset a setting to its default value.")
def unset_value(key: Annotated[_ConfigKey, typer.Argument(help="Setting to reset.")]) -> None:
    settings = get_settings()

    if key == "token":
        settings = settings.model_copy(update={"token": None})
    else:
        settings = settings.model_copy(update={"server_url": Settings.model_fields["server_url"].default})

    write_settings(settings)
    typer.echo(f"Reset {key} to its default")


@cmd.command("show", help="Print all settings as JSON. The token is masked.")
def show() -> None:
    typer.echo(get_settings().model_dump_json(indent=2))


@cmd.command("file", help="Print the path of the config file.")
def file() -> None:
    typer.echo(CONFIG_FILE)
