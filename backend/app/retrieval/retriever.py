"""CodeRetriever service class for top-k natural language semantic code search."""

from dataclasses import dataclass
import logging
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import FieldCondition, Filter, MatchValue

from app.core.config import settings
from app.infra.qdrant import get_qdrant_client
from app.integrations.embedding import BaseEmbedder, get_embeder

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class QueryResult:
    """Dataclass holding a single search result hit from Qdrant."""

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
    branch_id: int | None = None
    workspace_id: int | None = None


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
        self.collection_name = (
            collection_name or settings.qdrant.collection_name or "code_chunks"
        )

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        branch_id: int | None = None,
        workspace_id: int | None = None,
    ) -> list[QueryResult]:
        """Embeds natural language search query and retrieves top-k results from Qdrant.

        Args:
            query (str): Natural language search prompt/query.
            top_k (int): Number of top search results to return (default 5).
            branch_id (int | None): Optional target branch ID filter.
            workspace_id (int | None): Optional target workspace ID filter.

        Returns:
            list[QueryResult]: Ordered list of top-k search results with similarity scores.

        Raises:
            EmbeddingError: The query could not be embedded.
        """
        if not query or not query.strip():
            return []

        logger.info(
            "Searching Qdrant collection '%s' for query: '%s' (top_k=%d, workspace_id=%s, branch_id=%s)...",
            self.collection_name,
            query,
            top_k,
            workspace_id,
            branch_id,
        )

        # 1. Embed search query
        query_vector = list(self.embedder.embed_query(query))

        # 2. Build filter conditions if workspace_id or branch_id is specified
        conditions: list[Any] = []
        if workspace_id is not None:
            conditions.append(
                FieldCondition(
                    key="workspace_id",
                    match=MatchValue(value=workspace_id),
                )
            )
        if branch_id is not None:
            conditions.append(
                FieldCondition(
                    key="branch_id",
                    match=MatchValue(value=branch_id),
                )
            )
        query_filter = Filter(must=conditions) if conditions else None

        # 3. Search Qdrant collection for top-k nearest vector hits
        try:
            if hasattr(self.client, "query_points"):
                query_res = self.client.query_points(
                    collection_name=self.collection_name,
                    query=query_vector,
                    query_filter=query_filter,
                    limit=top_k,
                )
                hits = query_res.points
            else:
                hits = getattr(self.client, "search")(
                    collection_name=self.collection_name,
                    query_vector=query_vector,
                    query_filter=query_filter,
                    limit=top_k,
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
            res = QueryResult(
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
                branch_id=payload.get("branch_id"),
                workspace_id=payload.get("workspace_id"),
            )
            results.append(res)

        return results
