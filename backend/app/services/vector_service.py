"""Vector search service module handling workspace and branch code retrieval."""

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.engine.graph.service import GraphService
from app.model.user import User
from app.retrieval.retriever import CodeRetriever, QueryResult, _is_test_result
from app.schemas.vector import VectorSearchResult
from app.services.access_control import (
    resolve_accessible_project_ids,
)

logger = logging.getLogger(__name__)


def _spans_overlap(meta_a: dict[str, Any], meta_b: dict[str, Any]) -> bool:
    """Return True when two nodes in the same file have enclosing/nested byte spans.

    Args:
        meta_a (dict[str, Any]): Source metadata of the first node.
        meta_b (dict[str, Any]): Source metadata of the second node.

    Returns:
        bool: True if one node's byte span contains the other's in the same file.
    """
    file_a = meta_a.get("file_id")
    file_b = meta_b.get("file_id")
    if not file_a or file_a != file_b:
        return False
    a_start, a_end = meta_a.get("start_byte"), meta_a.get("end_byte")
    b_start, b_end = meta_b.get("start_byte"), meta_b.get("end_byte")
    if (
        not isinstance(a_start, int)
        or not isinstance(a_end, int)
        or not isinstance(b_start, int)
        or not isinstance(b_end, int)
    ):
        return False
    return (a_start <= b_start and b_end <= a_end) or (b_start <= a_start and a_end <= b_end)


class VectorService:
    """Service class for semantic vector code search across workspaces and repository branches."""

    def __init__(
        self,
        retriever: CodeRetriever,
        graph_service: GraphService,
        db_session: AsyncSession,
        current_agent: User,
    ) -> None:
        """Initializes VectorService with retriever, graph service, DB session, and agent context.

        Args:
            retriever (CodeRetriever): CodeRetriever instance.
            graph_service (GraphService): GraphService instance for Neo4j metadata and S3 reads.
            db_session (AsyncSession): Database session.
            current_agent (User): Authenticated MCP agent user.
        """
        self.retriever = retriever
        self.graph_service = graph_service
        self.db_session = db_session
        self.current_agent = current_agent

    def _hydrate_and_dedup(
        self,
        candidates: list[QueryResult],
        top_k: int,
        include_tests: bool,
        include_repo_id: bool,
    ) -> list[VectorSearchResult]:
        """Deduplicate nested byte spans via Neo4j metadata and batch-read raw code from S3.

        Args:
            candidates (list[QueryResult]): Over-fetched vector search hits ordered by score.
            top_k (int): Final maximum number of non-overlapping results to return.
            include_tests (bool): Whether test files/symbols are permitted.
            include_repo_id (bool): Whether to populate ``repository_id`` on each result.

        Returns:
            list[VectorSearchResult]: Deduplicated search results with raw source code.
        """
        if not candidates:
            return []

        node_ids = [hit.node_id for hit in candidates if hit.node_id]
        meta_by_id = self.graph_service.get_nodes_source_metadata(node_ids)

        selected: list[tuple[QueryResult, dict[str, Any]]] = []
        seen_ids: set[str] = set()
        for hit in candidates:
            if not hit.node_id or hit.node_id in seen_ids:
                continue
            meta = meta_by_id.get(hit.node_id)
            if meta is None or meta["project_id"] != hit.project_id:
                continue
            resolved_path = str(meta.get("file_path") or hit.file_path or "")
            if not include_tests and _is_test_result(resolved_path, hit.name):
                continue
            if any(_spans_overlap(meta, existing_meta) for _, existing_meta in selected):
                continue
            seen_ids.add(hit.node_id)
            selected.append((hit, meta))
            if len(selected) >= top_k:
                break

        if not selected:
            return []

        raw_code_by_id = self.graph_service.read_nodes_raw_code([meta for _, meta in selected])

        results: list[VectorSearchResult] = []
        for hit, meta in selected:
            file_path = str(meta.get("file_path") or hit.file_path or "")
            results.append(
                VectorSearchResult(
                    node_id=hit.node_id,
                    name=hit.name,
                    kind=hit.kind,
                    file_path=file_path,
                    start_row=meta.get("start_row"),
                    end_row=meta.get("end_row"),
                    repository_id=hit.repo_id if include_repo_id else None,
                    score=round(float(hit.score), 4),
                    raw_code=raw_code_by_id.get(hit.node_id, ""),
                )
            )
        return results

    async def search(
        self,
        workspace_id: int,
        query: str,
        top_k: int = 5,
        include_tests: bool = False,
    ) -> list[VectorSearchResult]:
        """Performs semantic code search limited to a specific authorized workspace.

        Args:
            workspace_id (int): Target workspace ID.
            query (str): Natural language search prompt.
            top_k (int, optional): Maximum number of hits to return (defaults to 5).
            include_tests (bool, optional): Include test files/functions. Defaults to False.

        Returns:
            list[VectorSearchResult]: Ranked, deduplicated search hits with raw source code.
        """
        project_ids = await resolve_accessible_project_ids(
            self.db_session, self.current_agent, workspace_id=workspace_id
        )
        if not project_ids:
            return []
        candidate_k = min(max(top_k * 4, 20), 60)
        candidates = self.retriever.retrieve(
            query=query,
            top_k=candidate_k,
            project_ids=project_ids,
            workspace_id=workspace_id,
            include_tests=include_tests,
        )
        return self._hydrate_and_dedup(
            candidates=candidates,
            top_k=top_k,
            include_tests=include_tests,
            include_repo_id=True,
        )

    async def search_repository(
        self,
        repository_id: int,
        query: str,
        top_k: int = 5,
        include_tests: bool = False,
    ) -> list[VectorSearchResult]:
        """Performs semantic code search within one repository (one branch).

        Args:
            repository_id (int): Target repository ID.
            query (str): Natural language search prompt.
            top_k (int, optional): Maximum number of hits to return (defaults to 5).
            include_tests (bool, optional): Include test files/functions. Defaults to False.

        Returns:
            list[VectorSearchResult]: Ranked, deduplicated search hits with raw source code.
        """
        project_ids = await resolve_accessible_project_ids(
            self.db_session, self.current_agent, repository_id=repository_id
        )
        if not project_ids:
            return []
        candidate_k = min(max(top_k * 4, 20), 60)
        candidates = self.retriever.retrieve(
            query=query,
            top_k=candidate_k,
            project_ids=project_ids,
            repo_id=repository_id,
            include_tests=include_tests,
        )
        return self._hydrate_and_dedup(
            candidates=candidates,
            top_k=top_k,
            include_tests=include_tests,
            include_repo_id=False,
        )
