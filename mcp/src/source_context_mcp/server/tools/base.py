from typing import Annotated

from mcp.server import MCPServer
from pydantic import Field

from source_context_mcp.server.dependencies import ApiClientDep
from source_context_mcp.server.formatting import to_compact_json


def register_tools(mcp: MCPServer) -> None:

    @mcp.tool(
        description=(
            "List, in ONE call, all accessible workspaces -> repositories (git_url + branch_name) -> "
            "projects (root directory + language) with their IDs. Call once at the start to resolve "
            "workspace_id, repository_id, and project_id, then reuse them; pass workspace_id to narrow the result."
        ),
        structured_output=False,
    )
    async def list_workspaces(
        client: ApiClientDep,
        workspace_id: Annotated[
            int | None,
            Field(default=None, description="Optional: only return this workspace.", ge=1),
        ] = None,
    ) -> str:
        params = {"workspace_id": workspace_id} if workspace_id is not None else None
        res = await client.get("/general/resources", params=params, response_model=list)
        return to_compact_json(res.result())
