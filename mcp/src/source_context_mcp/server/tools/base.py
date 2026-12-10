from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from pydantic import Field

from source_context_mcp.server.context import AppContext
from source_context_mcp.server.dependencies import ApiClientDep


def register_tools(mcp: MCPServer) -> None:

    @mcp.tool(
        description="Get the workspace_id and repository_id that the user mapped a local directory to "
        "(with `source-context-mcp map set`). "
        "Call this at the start, with the absolute path of your project root, before list_resources: "
        "if it returns the IDs you need, use them directly and skip list_resources. "
        "The path is looked up exactly as given (no parent-directory matching). 'matched' is false when no mapping "
        "exists for the path. A null value means it is not mapped: use list_resources for that value. "
        "A repository_id identifies one tracked branch; if the local checkout is on another branch, use "
        "list_resources to find the repository with the matching git_url and branch_name."
    )
    async def get_path_mapping(
        ctx: Context[AppContext],
        path: Annotated[
            str,
            Field(description="Absolute path of the project root, e.g. '/home/me/Repos/my-repo'."),
        ],
    ) -> dict[str, Any]:
        settings = ctx.request_context.lifespan_context.settings
        entry = settings.get_path_mapping(path)
        return {
            "path": path,
            "matched": entry is not None,
            "workspace_id": entry.workspace_id if entry is not None else None,
            "repository_id": entry.repository_id if entry is not None else None,
        }

    @mcp.tool(
        description="List, in ONE call, everything the current user can access as a tree: workspaces -> "
        "repositories (git_url + branch_name) -> projects (root directory + language), with IDs. "
        "Each repository is ONE tracked branch of a GitHub repository, so the same git_url appears once per "
        "tracked branch. Call get_path_mapping first; use this only when it returns a null workspace_id / "
        "repository_id, when the local checkout is on another branch than the mapped repository, or when you need "
        "a project_id. Call it once and reuse the IDs; pass workspace_id to shrink the result."
    )
    async def list_resources(
        client: ApiClientDep,
        workspace_id: Annotated[
            int | None,
            Field(default=None, description="Optional: only return this workspace.", ge=1),
        ] = None,
    ) -> Any:
        params = {"workspace_id": workspace_id} if workspace_id is not None else None
        res = await client.get("/general/resources", params=params, response_model=list)
        return res.result()
