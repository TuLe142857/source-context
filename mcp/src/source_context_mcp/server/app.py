from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from mcp.server import MCPServer

from source_context_mcp.core import ApiClient, get_settings
from source_context_mcp.core.metadata import get_package_version

from .context import AppContext
from .instructions import SERVER_DESCRIPTION, SERVER_INSTRUCTIONS
from .prompts import register_prompts
from .resources import register_resources
from .tools import register_tools


def create_life_span(server_url_override: str | None = None, token_override: str | None = None):
    @asynccontextmanager
    async def server_lifespan(app: MCPServer) -> AsyncIterator[AppContext]:
        settings = get_settings(
            server_url_override=server_url_override,
            token_override=token_override,
        )

        yield AppContext(
            api_client=ApiClient(
                base_url=settings.server_url,
                token=settings.token.get_secret_value() if settings.token is not None else None,
            ),
            settings=settings,
        )

    return server_lifespan


def create_server(server_url_override: str | None = None, token_override: str | None = None) -> MCPServer:
    """
    Create an MCPServer instance.

    Args:
        server_url_override: override default server URL
        token_override: override default Personal Access Token
    """

    life_span = create_life_span(server_url_override=server_url_override, token_override=token_override)

    server = MCPServer(
        name="source-context-mcp",
        lifespan=life_span,
        version=get_package_version(),
        description=SERVER_DESCRIPTION,
        instructions=SERVER_INSTRUCTIONS,
    )

    register_tools(server)
    register_resources(server)
    register_prompts(server)

    return server
