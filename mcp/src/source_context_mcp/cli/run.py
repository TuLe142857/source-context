import typer

from source_context_mcp.server import create_server

cmd = typer.Typer()


@cmd.command("run", help="Run the MCP server over stdio.")
def run(
    server_url_override: str | None = typer.Option(
        None, "--server-url", help="Server URL to use for this run instead of the saved one."
    ),
    token_override: str | None = typer.Option(
        None, "--token", help="Token to use for this run instead of the saved one."
    ),
) -> None:
    server = create_server(
        server_url_override=server_url_override,
        token_override=token_override,
    )
    server.run("stdio")
