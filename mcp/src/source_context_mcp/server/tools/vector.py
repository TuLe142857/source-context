from typing import Annotated

from mcp.server import MCPServer
from pydantic import Field

from source_context_mcp.server.dependencies import ApiClientDep
from source_context_mcp.server.formatting import format_code_search_results


def register_tools(mcp: MCPServer) -> None:

    @mcp.tool(
        description=(
            "Semantic code search within a repository by concept/behavior, returning matching symbols "
            "with deduplicated raw source code (excludes tests by default). Do not re-read returned code."
        ),
        structured_output=False,
    )
    async def search_in_repository(
        client: ApiClientDep,
        query: Annotated[str, Field(description="Natural language query describing behavior or concept.")],
        repository_id: Annotated[int, Field(ge=1, description="Repository ID.")],
        top_k: Annotated[int, Field(default=5, ge=1, le=50, description="Max results (default 5).")] = 5,
        include_tests: Annotated[bool, Field(default=False, description="Include test code (default False).")] = False,
    ) -> str:
        req_body = {
            "query": query,
            "top_k": top_k,
            "include_tests": include_tests,
        }
        res = await client.post(f"/vector/search/repositories/{repository_id}", req_body)
        return format_code_search_results(res.result())

    @mcp.tool(
        description=(
            "Workspace-wide semantic code search across all repositories by concept/behavior, returning "
            "matching symbols with deduplicated raw source code (excludes tests by default)."
        ),
        structured_output=False,
    )
    async def search_in_workspace(
        client: ApiClientDep,
        query: Annotated[str, Field(description="Natural language query describing behavior or concept.")],
        workspace_id: Annotated[int, Field(ge=1, description="Workspace ID.")],
        top_k: Annotated[int, Field(default=5, ge=1, le=50, description="Max results (default 5).")] = 5,
        include_tests: Annotated[bool, Field(default=False, description="Include test code (default False).")] = False,
    ) -> str:
        req_body = {
            "query": query,
            "top_k": top_k,
            "include_tests": include_tests,
        }
        res = await client.post(f"/vector/search/workspaces/{workspace_id}", req_body)
        return format_code_search_results(res.result())
