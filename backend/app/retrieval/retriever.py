"""CodeRetriever service class for top-k natural language semantic code search."""

import logging
from dataclasses import dataclass
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue

from app.core.config import settings
from app.infra.qdrant import get_qdrant_client
from app.integrations.embedding import BaseEmbedder, get_embeder

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class QueryResult:
    """Dataclass holding a single search result hit from Qdrant."""

    project_id: int
    node_id: str
    score: float
    name: str
    kind: str
    file_path: str
    signature: str
    summary: str | None
    docstring: str | None
    identifiers: list[str]
    formatted_embed_text: str | None
    payload: dict[str, Any] | None = None
    repo_id: int | None = None
    workspace_id: int | None = None


def _is_test_result(file_path: str, name: str) -> bool:
    """Check whether a vector search hit belongs to a test file or test symbol.

    Args:
        file_path (str): Stored file path for the hit.
        name (str): Symbol name for the hit.

    Returns:
        bool: True if the hit looks like test code, False otherwise.
    """
    lowered_name = (name or "").lower()
    if lowered_name.startswith("test_") or lowered_name.endswith("_test"):
        return True
    if not file_path:
        return False
    lowered_path = file_path.lower().replace("\\", "/")
    parts = lowered_path.split("/")
    filename = parts[-1]
    return (
        "tests" in parts
        or "test" in parts
        or "__tests__" in parts
        or filename.startswith("test_")
        or ".test." in filename
        or ".spec." in filename
    )


class CodeRetriever:
    """Retrieval service for natural language code search using an embedder and Qdrant."""

    def __init__(
        self,
        embedder: BaseEmbedder | None = None,
        client: QdrantClient | None = None,
        collection_name: str | None = None,
    ) -> None:
        """Initializes CodeRetriever.

        Args:
            embedder (BaseEmbedder | None): Optional embedder (defaults to the configured one).
                Must use the same model and dimensions as the indexed vectors.
            client (QdrantClient | None): Optional QdrantClient instance (defaults to singleton).
            collection_name (str | None): Target Qdrant collection name.
        """
        self.embedder = embedder or get_embeder()
        self.client = client or get_qdrant_client()
        self.collection_name = collection_name or settings.qdrant.collection_name or "code_chunks"

    def retrieve(
        self,
        query: str,
        project_ids: list[int],
        top_k: int = 5,
        repo_id: int | None = None,
        workspace_id: int | None = None,
        include_tests: bool = False,
    ) -> list[QueryResult]:
        """Embeds natural language search query and retrieves top-k results from Qdrant.

        Args:
            query (str): Natural language search prompt/query.
            project_ids: Authorized active graph UIDs.
            top_k (int): Number of top search results to return (default 5).
            repo_id (int | None): Optional target repository ID filter.
            workspace_id (int | None): Optional target workspace ID filter.
            include_tests (bool, optional): Include test files/functions when True.
                Defaults to False (prioritizes production code).

        Returns:
            list[QueryResult]: Ordered list of top-k search results with similarity scores.

        Raises:
            EmbeddingError: The query could not be embedded.
        """
        allowed = {uid for uid in project_ids if uid > 0}
        if not allowed or not query or not query.strip():
            return []

        logger.info(
            "Searching Qdrant collection '%s' for query: '%s' (top_k=%d, workspace_id=%s, repo_id=%s)...",
            self.collection_name,
            query,
            top_k,
            workspace_id,
            repo_id,
        )

        # 1. Embed search query
        query_vector = list(self.embedder.embed_query(query))

        conditions: list[Any] = [
            FieldCondition(key="project_id", match=MatchAny(any=sorted(allowed))),
        ]
        if workspace_id is not None:
            conditions.append(
                FieldCondition(
                    key="workspace_id",
                    match=MatchValue(value=workspace_id),
                )
            )
        if repo_id is not None:
            conditions.append(
                FieldCondition(
                    key="repo_id",
                    match=MatchValue(value=repo_id),
                )
            )
        query_filter = Filter(must=conditions)

        # 3. Search Qdrant collection for top-k nearest vector hits
        fetch_limit = top_k if include_tests else min(max(top_k * 4, 20), 60)
        try:
            if hasattr(self.client, "query_points"):
                query_res = self.client.query_points(
                    collection_name=self.collection_name,
                    query=query_vector,
                    query_filter=query_filter,
                    limit=fetch_limit,
                )
                hits = query_res.points
            else:
                hits = getattr(self.client, "search")(  # noqa: B009
                    collection_name=self.collection_name,
                    query_vector=query_vector,
                    query_filter=query_filter,
                    limit=fetch_limit,
                )
        except Exception as exc:
            logger.error(
                "Error querying Qdrant collection '%s': %s",
                self.collection_name,
                exc,
            )
            return []

        results: list[QueryResult] = []
        for hit in hits:
            payload = hit.payload or {}
            project_id = payload.get("project_id")
            if (
                type(project_id) is not int
                or project_id not in allowed
                or type(payload.get("indexing_job_id")) is not int
            ):
                continue
            res = QueryResult(
                project_id=project_id,
                node_id=str(payload.get("node_id", "")),
                score=float(hit.score),
                name=payload.get("name", "unnamed"),
                kind=payload.get("kind", "unknown"),
                file_path=payload.get("file_path", ""),
                signature=payload.get("signature", ""),
                summary=payload.get("summary"),
                docstring=payload.get("docstring"),
                identifiers=payload.get("identifiers", []),
                formatted_embed_text=payload.get("formatted_embed_text"),
                payload=None,
                repo_id=payload.get("repo_id"),
                workspace_id=payload.get("workspace_id"),
            )
            results.append(res)

        if not include_tests:
            non_test_results = [item for item in results if not _is_test_result(item.file_path, item.name)]
            if non_test_results:
                return non_test_results[:top_k]

        return results[:top_k]
