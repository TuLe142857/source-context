import asyncio
import logging
from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field

from source_context_mcp.core.api_client import ApiClient
from source_context_mcp.server.dependencies import ApiClientDep
from source_context_mcp.server.formatting import format_code_search_results, to_compact_json

logger = logging.getLogger(__name__)


async def _fetch_node_snippet(client: ApiClient, node_id: str | None) -> str | None:
    """Safely retrieves the source code snippet of a node via the graph API.

    Args:
        client (ApiClient): The API client.
        node_id (str | None): The node ID.

    Returns:
        str | None: The code snippet if found, else None.
    """
    if not node_id:
        return None
    try:
        res = await client.get(f"/graph/nodes/{node_id}/content")
        if res.success and isinstance(res.data, str):
            return res.data
        return None
    except Exception as exc:
        logger.debug("Failed to fetch snippet for node %s: %s", node_id, exc)
        return None


def register_tools(mcp: MCPServer) -> None:

    @mcp.tool(
        description=(
            "Semantic code search by concept/behavior returning matching symbols and their source code snippets "
            "(excludes tests by default). Do not re-read returned snippets."
        ),
        structured_output=False,
    )
    async def search_code_snippets(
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
        raw_results = res.result()

        if not isinstance(raw_results, list):
            return to_compact_json(raw_results)

        # Concurrently fetch source code snippets for all matched nodes
        node_ids = [
            str(item["node_id"]) if isinstance(item, dict) and item.get("node_id") else None for item in raw_results
        ]
        snippets = await asyncio.gather(*[_fetch_node_snippet(client, nid) for nid in node_ids])

        results: list[dict[str, Any]] = []
        for idx, item in enumerate(raw_results):
            if isinstance(item, dict):
                results.append(
                    {
                        "node_id": item.get("node_id"),
                        "name": item.get("name"),
                        "kind": item.get("kind"),
                        "file_path": item.get("file_path"),
                        "score": round(float(item.get("score", 0.0)), 4),
                        "code_snippet": snippets[idx] or "",
                    }
                )
            else:
                results.append(item)

        return format_code_search_results(results)

    @mcp.tool(
        description=(
            "Lightweight semantic symbol lookup returning node_id, name, and file_path without code snippets "
            "(excludes tests by default)."
        ),
        structured_output=False,
    )
    async def search_symbols_metadata(
        client: ApiClientDep,
        query: Annotated[str, Field(description="Natural language query describing the symbol or concept.")],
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
        raw_results = res.result()

        if isinstance(raw_results, list):
            metadata_results: list[dict[str, Any]] = []
            for item in raw_results:
                if isinstance(item, dict):
                    metadata_results.append(
                        {
                            "node_id": item.get("node_id"),
                            "name": item.get("name"),
                            "kind": item.get("kind"),
                            "file_path": item.get("file_path"),
                            "score": round(float(item.get("score", 0.0)), 4),
                        }
                    )
                else:
                    metadata_results.append(item)
            return to_compact_json(metadata_results)

        return to_compact_json(raw_results)

    @mcp.tool(
        description="Alias for search_code_snippets.",
        structured_output=False,
    )
    async def search_in_repository(
        client: ApiClientDep,
        query: Annotated[str, Field(description="Natural language query.")],
        repository_id: Annotated[int, Field(ge=1, description="Repository ID.")],
        top_k: Annotated[int, Field(default=5, ge=1, le=50, description="Max results (default 5).")] = 5,
        include_tests: Annotated[bool, Field(default=False, description="Include test code (default False).")] = False,
    ) -> str:
        return await search_code_snippets(
            client=client,
            query=query,
            repository_id=repository_id,
            top_k=top_k,
            include_tests=include_tests,
        )

    @mcp.tool(
        description="Workspace-wide semantic search across all repositories (excludes tests by default).",
        structured_output=False,
    )
    async def search_in_workspace(
        client: ApiClientDep,
        query: Annotated[str, Field(description="Natural language query.")],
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
        raw_results = res.result()

        if isinstance(raw_results, list):
            results: list[dict[str, Any]] = []
            for item in raw_results:
                if isinstance(item, dict):
                    results.append(
                        {
                            "node_id": item.get("node_id"),
                            "name": item.get("name"),
                            "kind": item.get("kind"),
                            "file_path": item.get("file_path"),
                            "score": round(float(item.get("score", 0.0)), 4),
                        }
                    )
                else:
                    results.append(item)
            return to_compact_json(results)

        return to_compact_json(raw_results)
