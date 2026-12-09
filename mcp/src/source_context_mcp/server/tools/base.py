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
        "Call this at the start, with the absolute path of your project root, before list_workspaces / "
        "list_repositories: if it returns the IDs you need, use them directly and skip the listing tools. "
        "The path is looked up exactly as given (no parent-directory matching). 'matched' is false when no mapping "
        "exists for the path. A null value means it is not mapped: use the listing tools for that value. "
        "A repository_id identifies one tracked branch; if the local checkout is on another branch, use "
        "list_repositories to find the repository with the matching branch_name."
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
        description="List all workspaces accessible to the current user. If you only need the workspace of the "
        "current project, call get_path_mapping first; use this only when it returns a null workspace_id."
    )
    async def list_workspaces(client: ApiClientDep) -> Any:
        res = await client.get("/general/workspaces", response_model=list)
        return res.result()

    @mcp.tool(
        description="List all repositories in a workspace. Each repository is ONE tracked branch of a GitHub "
        "repository (see branch_name), so the same GitHub repository appears once per tracked branch. "
        "If you only need the repository of the current project, call get_path_mapping first; use this only "
        "when it returns a null repository_id."
    )
    async def list_repositories(
        client: ApiClientDep,
        workspace_id: Annotated[int, Field(description="Workspace ID.", ge=1)],
    ) -> Any:
        res = await client.post("/general/repositories", {"workspace_id": workspace_id})
        return res.result()

    @mcp.tool(description="List all projects (root directory + language) of a repository.")
    async def list_projects(
        client: ApiClientDep,
        repository_id: Annotated[int, Field(description="Repository ID.", ge=1)],
    ) -> Any:
        res = await client.post("/general/projects", {"repository_id": repository_id})
        return res.result()

    @mcp.tool(
        description="Get a comprehensive technical overview and architecture summary of a repository in ONE single "
        "call. Returns summary, primary language, frameworks, tech stack, sub-projects (e.g. backend/frontend), "
        "key entrypoints, and directory structure map. "
        "Call this at the start of exploring or analyzing a repository, once you have its repository_id (from "
        "get_path_mapping, or list_repositories if not mapped), before listing files or reading directories. "
        "It gives the architectural blueprint and entrypoints, reducing exploratory tool calls and tokens."
    )
    async def get_repository_overview(
        client: ApiClientDep,
        repository_id: Annotated[int, Field(description="Repository ID.", ge=1)],
        workspace_id: Annotated[
            int | None,
            Field(
                default=None,
                description="Optional Workspace ID. If omitted, resolved across accessible workspaces.",
                ge=1,
            ),
        ] = None,
        include_readme: Annotated[
            bool,
            Field(
                default=False,
                description="Whether to include full raw README markdown (default False to conserve tokens).",
            ),
        ] = False,
    ) -> Any:
        req_body: dict[str, Any] = {
            "repository_id": repository_id,
            "include_readme": include_readme,
        }
        if workspace_id is not None:
            req_body["workspace_id"] = workspace_id
        res = await client.post("/general/repository-overview", req_body)
        return res.result()
