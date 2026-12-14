from typing import Annotated

from mcp.server import MCPServer
from pydantic import Field

from source_context_mcp.server.dependencies import ApiClientDep
from source_context_mcp.server.formatting import to_compact_json


def register_tools(mcp: MCPServer) -> None:

    @mcp.tool(
        description="List, in ONE call, everything the current user can access as a tree: workspaces -> "
        "repositories (git_url + branch_name) -> projects (root directory + language), with IDs. "
        "Each repository is ONE tracked branch of a GitHub repository, so the same git_url appears once per "
        "tracked branch. Call it at the start to resolve the workspace_id, repository_id and project_id you need: "
        "match the local checkout (`git remote get-url origin`, `git branch --show-current`) against git_url and "
        "branch_name, or use the names the user gives. If several repositories match, ask the user. "
        "Call it once and reuse the IDs; pass workspace_id to shrink the result.",
        structured_output=False,
    )
    async def list_resources(
        client: ApiClientDep,
        workspace_id: Annotated[
            int | None,
            Field(default=None, description="Optional: only return this workspace.", ge=1),
        ] = None,
    ) -> str:
        params = {"workspace_id": workspace_id} if workspace_id is not None else None
        res = await client.get("/general/resources", params=params, response_model=list)
        return to_compact_json(res.result())
