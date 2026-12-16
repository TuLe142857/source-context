from typing import Annotated

from mcp.server import MCPServer
from pydantic import Field

from source_context_mcp.server.dependencies import ApiClientDep
from source_context_mcp.server.formatting import to_compact_json


def register_tools(mcp: MCPServer) -> None:

    @mcp.tool(
        description="List detected API endpoints (e.g. REST routes) with signatures, handler locations and protocol "
        "details (REST http_method, path and path_params). Use handler_node_id with get_node_content or get_callers. "
        "API IDs are valid while the owning index is active.",
        structured_output=False,
    )
    async def list_api_endpoints_in_project(
        client: ApiClientDep,
        project_id: Annotated[str, Field(description="Project ID.")],
    ) -> str:
        res = await client.get(f"/api-map/projects/{project_id}/endpoints")
        return to_compact_json(res.result())

    @mcp.tool(
        description="List detected outgoing API calls (e.g. HTTP requests) with signatures, call locations, target "
        "hints and protocol details (REST http_method and path). API IDs are valid while the owning index is active.",
        structured_output=False,
    )
    async def list_api_calls_in_project(
        client: ApiClientDep,
        project_id: Annotated[str, Field(description="Project ID.")],
    ) -> str:
        res = await client.get(f"/api-map/projects/{project_id}/calls")
        return to_compact_json(res.result())
