import json
import os

import typer

from .core.metadata import get_package_version
from .core.settings import (
    CONFIG_DIR,
    CONFIG_FILE,
    PathSetting,
    get_settings,
    get_settings_with_overrides,
    write_settings,
)
from .server import create_server

cli = typer.Typer()


@cli.command(name="run", help="Run the MCP server")
def run(
    server_url_override: str | None = typer.Option(
        None, "--server-url", help="Server url to override for this session"
    ),
    pat_override: str | None = typer.Option(None, "--token", help="Token to override for this session"),
):
    server = create_server(
        base_url_override=server_url_override,
        pat_override=pat_override,
    )
    server.run("stdio")


@cli.command(name="config", help="Configure the MCP server")
def config(
    server_url: str | None = typer.Option(None, "--server-url", help="Server URL"),
    token: str | None = typer.Option(None, "--token", help="Personal Access Token"),
):
    settings = get_settings_with_overrides(
        server_url_override=server_url,
        pat_override=token,
    )
    write_settings(settings)
    typer.echo(f"Config saved to {CONFIG_FILE}")


@cli.command(
    name="path",
    help="Show, set or remove the default workspace/repository of a local directory. "
    "With no option: show the current setting. With --workspace-id/--repo-id: set them (other values are kept). "
    "With --remove: delete the setting.",
)
def path_config(
    path: str = typer.Argument(".", help="Local directory. Default: current directory"),
    workspace_id: int | None = typer.Option(None, "--workspace-id", min=1, help="Default workspace ID"),
    repository_id: int | None = typer.Option(None, "--repo-id", min=1, help="Default repository ID"),
    remove: bool = typer.Option(False, "--remove", help="Remove the setting of this directory"),
):
    # Absolute, without trailing slash or '..', but symlinks kept: should match the path the agent sends.
    host_path = os.path.abspath(os.path.expanduser(path))
    settings = get_settings()
    path_settings = dict(settings.path_settings)

    if remove:
        if workspace_id is not None or repository_id is not None:
            raise typer.BadParameter("--remove cannot be used with --workspace-id/--repo-id")
        if path_settings.pop(host_path, None) is None:
            typer.echo(f"No settings for {host_path}", err=True)
            raise typer.Exit(1)
        write_settings(settings.model_copy(update={"path_settings": path_settings}))
        typer.echo(f"Removed settings for {host_path}")
        return

    if workspace_id is None and repository_id is None:
        entry = path_settings.get(host_path)
        if entry is None:
            typer.echo(f"No settings for {host_path}", err=True)
            raise typer.Exit(1)
        typer.echo(json.dumps({host_path: entry.model_dump()}, indent=2, ensure_ascii=False))
        return

    if not os.path.isdir(host_path):
        typer.echo(f"Warning: {host_path} is not an existing directory", err=True)

    updates = {"workspace_id": workspace_id, "repository_id": repository_id}
    entry = path_settings.get(host_path, PathSetting())
    entry = entry.model_copy(update={k: v for k, v in updates.items() if v is not None})
    path_settings[host_path] = entry
    write_settings(settings.model_copy(update={"path_settings": path_settings}))
    typer.echo(json.dumps({host_path: entry.model_dump()}, indent=2, ensure_ascii=False))
    typer.echo(f"Saved to {CONFIG_FILE}")


@cli.command(name="show-config", help="Show the MCP server's configuration")
def show_config():
    settings = get_settings()
    settings_json = settings.model_dump_json(indent=2)

    typer.echo(f"Configuration file: {CONFIG_FILE}")
    typer.echo("Note: Secret value will be display as ***")
    typer.echo(settings_json)


@cli.command(name="config-dir", help="Show the MCP server's configuration directory")
def show_config_dir():
    typer.echo(CONFIG_DIR)


@cli.callback(invoke_without_command=True)
def version_check(
    version: bool = typer.Option(False, "--version", "-v", help="Show version"),
):
    if version:
        typer.echo(get_package_version())
