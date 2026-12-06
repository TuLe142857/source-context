import os

import typer

from source_context_mcp.core.settings import CONFIG_FILE, PathMapping, get_settings, write_settings

from ._common import echo_json, fail, to_host_path

cmd = typer.Typer(
    name="map",
    help="Map local directories to a workspace/repository, so the agent can get their IDs with get_path_mapping.",
    no_args_is_help=True,
)

PathArg = typer.Argument(".", help="Local directory. Default: current directory.")


def save_path_mapping(host_path: str, workspace_id: int | None, repository_id: int | None) -> PathMapping:
    """Create or update the mapping of ``host_path``. ``None`` values keep the current value."""
    settings = get_settings()
    path_mappings = dict(settings.path_mappings)
    updates = {"workspace_id": workspace_id, "repository_id": repository_id}
    mapping = path_mappings.get(host_path, PathMapping())
    mapping = mapping.model_copy(update={k: v for k, v in updates.items() if v is not None})
    path_mappings[host_path] = mapping
    write_settings(settings.model_copy(update={"path_mappings": path_mappings}))
    return mapping


@cmd.command("set", help="Map a directory to a workspace/repository. Options left out keep their current value.")
def set_mapping(
    path: str = PathArg,
    workspace_id: int | None = typer.Option(None, "--workspace-id", min=1, help="Workspace ID."),
    repository_id: int | None = typer.Option(None, "--repository-id", min=1, help="Repository ID."),
) -> None:
    if workspace_id is None and repository_id is None:
        raise typer.BadParameter("give --workspace-id and/or --repository-id")

    host_path = to_host_path(path)
    if not os.path.isdir(host_path):
        typer.echo(f"Warning: {host_path} is not an existing directory", err=True)

    mapping = save_path_mapping(host_path, workspace_id, repository_id)
    echo_json({host_path: mapping.model_dump()})
    typer.echo(f"Saved to {CONFIG_FILE}")


@cmd.command("show", help="Print the mapping of a directory, as the get_path_mapping tool sees it.")
def show_mapping(path: str = PathArg) -> None:
    host_path = to_host_path(path)
    mapping = get_settings().get_path_mapping(host_path)
    if mapping is None:
        fail(f"{host_path} is not mapped")
    echo_json({host_path: mapping.model_dump()})


@cmd.command("list", help="Print all mappings.")
def list_mappings() -> None:
    echo_json({host_path: mapping.model_dump() for host_path, mapping in get_settings().path_mappings.items()})


@cmd.command("remove", help="Remove the mapping of a directory.")
def remove_mapping(path: str = PathArg) -> None:
    host_path = to_host_path(path)
    settings = get_settings()
    path_mappings = dict(settings.path_mappings)
    if path_mappings.pop(host_path, None) is None:
        fail(f"{host_path} is not mapped")
    write_settings(settings.model_copy(update={"path_mappings": path_mappings}))
    typer.echo(f"Removed the mapping of {host_path}")
