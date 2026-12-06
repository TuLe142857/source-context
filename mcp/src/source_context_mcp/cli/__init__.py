import typer

from source_context_mcp.core.metadata import get_package_version

from .config import cmd as config_cmd
from .path_mapping import cmd as path_mapping_cmd
from .run import cmd as run_cmd

cli = typer.Typer(help="Source Context MCP server and its configuration.", no_args_is_help=True)

cli.add_typer(run_cmd)
cli.add_typer(config_cmd)
cli.add_typer(path_mapping_cmd)


@cli.callback(invoke_without_command=True)
def version_check(
    version: bool = typer.Option(False, "--version", help="Show the version and exit."),
) -> None:
    if version:
        typer.echo(get_package_version())
        raise typer.Exit()


__all__ = ["cli"]
