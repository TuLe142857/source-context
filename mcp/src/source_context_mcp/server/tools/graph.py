from typing import Annotated, Any, Literal

from mcp.server import MCPServer
from pydantic import Field

from source_context_mcp.server.dependencies import ApiClientDep
from source_context_mcp.server.formatting import (
    format_call_hierarchy_response,
    format_callees_response,
    format_callers_response,
    format_file_structure,
    to_compact_json,
)


def register_tools(mcp: MCPServer) -> None:

    @mcp.tool(description="List all files in a project.", structured_output=False)
    async def list_files_in_project(
        client: ApiClientDep,
        project_id: Annotated[str, Field(description="Project ID.")],
    ) -> str:
        res = await client.get(f"/graph/projects/{project_id}/files")
        return to_compact_json(res.result())

    @mcp.tool(
        description=(
            "Return a file's compact AST outline (type, signature, line range, and node id for each "
            "class/method/function) to locate symbols before reading specific lines."
        ),
        structured_output=False,
    )
    async def get_file_structure(
        client: ApiClientDep,
        file: Annotated[str | None, Field(default=None, description="File name or relative path.")] = None,
        file_id: Annotated[str | None, Field(default=None, description="File UUID if known.")] = None,
        repository_id: Annotated[int | None, Field(default=None, description="Repository ID.")] = None,
        workspace_id: Annotated[int | None, Field(default=None, description="Workspace ID.")] = None,
    ) -> str:
        target = file or file_id
        if not target:
            raise ValueError("Either 'file' or 'file_id' must be provided.")

        params: dict[str, Any] = {"file": target}
        if repository_id is not None:
            params["repository_id"] = repository_id
        if workspace_id is not None:
            params["workspace_id"] = workspace_id

        res = await client.get("/graph/files/structure", params=params)
        return format_file_structure(res.result())

    @mcp.tool(
        description=(
            "Read raw source code (full file or 1-based line_start..line_end slice) when exact code body is needed. "
            "Prefer graph/search tools over reading multiple files."
        ),
        structured_output=False,
    )
    async def get_file_content(
        client: ApiClientDep,
        file: Annotated[str | None, Field(default=None, description="File name or relative path.")] = None,
        file_id: Annotated[str | None, Field(default=None, description="File UUID if known.")] = None,
        line_start: Annotated[int | None, Field(default=None, ge=1, description="1-based start line.")] = None,
        line_end: Annotated[int | None, Field(default=None, ge=1, description="1-based end line (inclusive).")] = None,
        repository_id: Annotated[int | None, Field(default=None, description="Repository ID.")] = None,
        workspace_id: Annotated[int | None, Field(default=None, description="Workspace ID.")] = None,
    ) -> str:
        target = file or file_id
        if not target:
            raise ValueError("Either 'file' or 'file_id' must be provided.")

        params: dict[str, Any] = {"file": target}
        if line_start is not None:
            params["line_start"] = line_start
        if line_end is not None:
            params["line_end"] = line_end
        if repository_id is not None:
            params["repository_id"] = repository_id
        if workspace_id is not None:
            params["workspace_id"] = workspace_id

        res = await client.get("/graph/files/content", params=params)
        result = res.result()
        return "" if result is None else str(result)

    @mcp.tool(description="Get node metadata: id, name, file_id, position in file.", structured_output=False)
    async def get_node_info(
        client: ApiClientDep,
        node_id: Annotated[str, Field(description="Node ID.")],
    ) -> str:
        res = await client.get(f"/graph/nodes/{node_id}")
        return to_compact_json(res.result())

    @mcp.tool(description="Get node source content.", structured_output=False)
    async def get_node_content(
        client: ApiClientDep,
        node_id: Annotated[str, Field(description="Node ID.")],
    ) -> str:
        res = await client.get(f"/graph/nodes/{node_id}/content")
        result = res.result()
        return "" if result is None else str(result)

    @mcp.tool(
        description=(
            "Get direct 1-level callers of a symbol across a workspace (excludes tests by default). "
            "Returns Markdown with target code plus each caller's location, `api=...` route if an API handler, "
            "call lines, capped raw code for API handlers or callers with `caller_count > 0` (falling back to "
            "summaries when over budget), unlinked AST call sites matching the symbol name when SCIP edges are "
            "missing, and other files importing the target module. `workspace_id` is optional when only one "
            "workspace is accessible. Do not re-read callers whose code is already returned."
        ),
        structured_output=False,
    )
    async def get_callers(
        client: ApiClientDep,
        workspace_id: Annotated[
            int | None,
            Field(default=None, ge=1, description="Workspace ID (optional when only one workspace is accessible)."),
        ] = None,
        symbol: Annotated[str | None, Field(default=None, description="Symbol name.")] = None,
        node_id: Annotated[str | None, Field(default=None, description="Node UUID (for level-2 drilldown).")] = None,
        file: Annotated[str | None, Field(default=None, description="File containing the target symbol.")] = None,
        repository_id: Annotated[
            int | None, Field(default=None, ge=1, description="Repository ID to disambiguate target.")
        ] = None,
        include_tests: Annotated[
            bool, Field(default=False, description="Include test callers (default False).")
        ] = False,
        include_target_code: Annotated[
            bool, Field(default=True, description="Include target raw code (set False if already known).")
        ] = True,
    ) -> str:
        params: dict[str, Any] = {
            "include_tests": include_tests,
            "include_target_code": include_target_code,
        }
        if workspace_id is not None:
            params["workspace_id"] = workspace_id
        if symbol:
            params["symbol"] = symbol
        if node_id:
            params["node_id"] = node_id
        if file:
            params["file"] = file
        if repository_id is not None:
            params["repository_id"] = repository_id

        if not symbol and not node_id:
            raise ValueError("Either 'symbol' or 'node_id' must be provided.")

        res = await client.get("/graph/nodes/callers", params=params)
        return format_callers_response(res.result())

    @mcp.tool(
        description=(
            "Get direct 1-level callees of a symbol across a workspace (excludes tests by default) with capped "
            "raw source code (falling back to summaries when over budget), call lines, `callee_count`, and "
            "unlinked outgoing AST calls when SCIP edges are missing. `workspace_id` is optional when only one "
            "workspace is accessible. Do not re-read callees returned here."
        ),
        structured_output=False,
    )
    async def get_callees(
        client: ApiClientDep,
        workspace_id: Annotated[
            int | None,
            Field(default=None, ge=1, description="Workspace ID (optional when only one workspace is accessible)."),
        ] = None,
        symbol: Annotated[str | None, Field(default=None, description="Symbol name.")] = None,
        node_id: Annotated[str | None, Field(default=None, description="Node UUID (for level-2 drilldown).")] = None,
        file: Annotated[str | None, Field(default=None, description="File containing the target symbol.")] = None,
        repository_id: Annotated[
            int | None, Field(default=None, ge=1, description="Repository ID to disambiguate target.")
        ] = None,
        include_tests: Annotated[
            bool, Field(default=False, description="Include test callees (default False).")
        ] = False,
        include_target_code: Annotated[
            bool, Field(default=True, description="Include target raw code (set False if already known).")
        ] = True,
    ) -> str:
        params: dict[str, Any] = {
            "include_tests": include_tests,
            "include_target_code": include_target_code,
        }
        if workspace_id is not None:
            params["workspace_id"] = workspace_id
        if symbol:
            params["symbol"] = symbol
        if node_id:
            params["node_id"] = node_id
        if file:
            params["file"] = file
        if repository_id is not None:
            params["repository_id"] = repository_id

        if not symbol and not node_id:
            raise ValueError("Either 'symbol' or 'node_id' must be provided.")

        res = await client.get("/graph/nodes/callees", params=params)
        return format_callees_response(res.result())

    @mcp.tool(
        description=(
            "Get a compact multi-level call tree (incoming callers and/or outgoing callees, excludes tests by default) "
            "with file:line, `call=[...]`, `api=...` routes, summaries, plus factual AST evidence for dynamic "
            "dispatch (`Unlinked call sites`) and dynamic imports (`Other files importing these modules`). "
            "Supports `depth` up to 10 (prefer `include_code=False` for deep impact trees; set `include_code=True` "
            "to fetch capped raw code for target, depth-1 neighbors, API handlers, and leaf nodes). "
            "`workspace_id` is optional when only one workspace is accessible."
        ),
        structured_output=False,
    )
    async def get_call_hierarchy(
        client: ApiClientDep,
        workspace_id: Annotated[
            int | None,
            Field(default=None, ge=1, description="Workspace ID (optional when only one workspace is accessible)."),
        ] = None,
        symbol: Annotated[str | None, Field(default=None, description="Symbol name.")] = None,
        node_id: Annotated[str | None, Field(default=None, description="Node UUID.")] = None,
        file: Annotated[str | None, Field(default=None, description="File containing the target symbol.")] = None,
        repository_id: Annotated[
            int | None, Field(default=None, ge=1, description="Repository ID to disambiguate target.")
        ] = None,
        direction: Annotated[
            Literal["both", "incoming", "outgoing"],
            Field(default="both", description="'both', 'incoming', or 'outgoing'."),
        ] = "both",
        depth: Annotated[int, Field(default=3, ge=1, le=10, description="Max call levels (1-10, default 3).")] = 3,
        max_nodes: Annotated[
            int, Field(default=100, ge=1, le=300, description="Max nodes per direction (default 100, max 300).")
        ] = 100,
        include_tests: Annotated[bool, Field(default=False, description="Include test files (default False).")] = False,
        include_code: Annotated[
            bool,
            Field(
                default=False,
                description="Include raw source code for target, depth-1 neighbors, API handlers, and leaf nodes.",
            ),
        ] = False,
    ) -> str:
        params: dict[str, Any] = {
            "direction": direction,
            "depth": depth,
            "max_nodes": max_nodes,
            "include_tests": include_tests,
            "include_code": include_code,
        }
        if workspace_id is not None:
            params["workspace_id"] = workspace_id
        if symbol:
            params["symbol"] = symbol
        if node_id:
            params["node_id"] = node_id
        if file:
            params["file"] = file
        if repository_id is not None:
            params["repository_id"] = repository_id

        if not symbol and not node_id:
            raise ValueError("Either 'symbol' or 'node_id' must be provided.")

        res = await client.get("/graph/nodes/call-hierarchy", params=params)
        return format_call_hierarchy_response(res.result())

    @mcp.tool(
        description=(
            "FIND UNUSED / DEAD CODE (PROJECT): Identify all functions, methods, and classes across the entire project "
            "that are not called or referenced anywhere."
        ),
        structured_output=False,
    )
    async def find_unused_nodes_in_project(
        client: ApiClientDep,
        project_id: Annotated[str, Field(description="Project ID.")],
    ) -> str:
        res = await client.get(f"/graph/projects/{project_id}/unused-nodes")
        return to_compact_json(res.result())

    @mcp.tool(
        description=(
            "FIND UNUSED / DEAD CODE (FILE): Identify top-level functions, methods, or classes in a specific file "
            "that have ZERO incoming call or reference edges anywhere in the codebase (excluding tests). "
            "Answers 'identify any top-level functions in file X that are not called or referenced anywhere'."
        ),
        structured_output=False,
    )
    async def find_unused_nodes_in_file(
        client: ApiClientDep,
        file_id: Annotated[str, Field(description="File ID (UUID) obtained from get_file_structure.")],
    ) -> str:
        res = await client.get(f"/graph/files/{file_id}/unused-nodes")
        return to_compact_json(res.result())
