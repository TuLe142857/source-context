from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field

from source_context_mcp.server.dependencies import ApiClientDep
from source_context_mcp.server.formatting import format_api_endpoints, to_compact_json


def register_tools(mcp: MCPServer) -> None:

    @mcp.tool(
        description=(
            "List API endpoints (e.g. REST routes) served by a project as compact Markdown "
            "(excludes test files by default). Shows route signature (with unmounted router hint when "
            "applicable), handler location, and `handler_id` for `get_callers`/`get_node_content`. "
            "Use `path_prefix` to filter by route or file path."
        ),
        structured_output=False,
    )
    async def list_api_endpoints_in_project(
        client: ApiClientDep,
        project_id: Annotated[str, Field(description="Project ID.")],
        include_tests: Annotated[
            bool, Field(default=False, description="Include endpoints declared in test files (default False).")
        ] = False,
        path_prefix: Annotated[
            str | None,
            Field(default=None, description="Optional route path or file path substring filter."),
        ] = None,
    ) -> str:
        params: dict[str, Any] = {"include_tests": include_tests}
        if path_prefix:
            params["path_prefix"] = path_prefix
        res = await client.get(f"/api-map/projects/{project_id}/endpoints", params=params)
        return format_api_endpoints(res.result())

    @mcp.tool(
        description="List outgoing API calls (e.g. HTTP requests) made by a project: signature, call node, target "
        "host, protocol-specific `details` (REST: http_method, path), and `targets` - the endpoints each call "
        "resolves to, possibly in other projects (empty when unresolved).",
        structured_output=False,
    )
    async def list_api_calls_in_project(
        client: ApiClientDep,
        project_id: Annotated[str, Field(description="Project ID.")],
    ) -> str:
        res = await client.get(f"/api-map/projects/{project_id}/calls")
        return to_compact_json(res.result())
