"""Qdrant client singleton factory and vector store management module."""

import logging
import uuid
from functools import lru_cache
from typing import TYPE_CHECKING

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    UpdateStatus,
    VectorParams,
)

from app.core.config import settings
from app.embedding.utils import EnrichedNodeData

if TYPE_CHECKING:
    from app.engine.graph.model import ProjectNodeModel

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_qdrant_client() -> QdrantClient:
    """Returns a cached, singleton instance of QdrantClient.

    Connects to the Qdrant Docker service configured in settings.
    Raises ConnectionError if the server is unreachable.
    """
    api_key = settings.qdrant.api_key.get_secret_value() if settings.qdrant.api_key else None
    if not api_key or api_key.strip() == "":
        api_key = None

    client = QdrantClient(
        host=settings.qdrant.host,
        port=settings.qdrant.port,
        grpc_port=settings.qdrant.grpc_port,
        api_key=api_key,
        prefer_grpc=False,
        https=False,
    )

    # Test connectivity
    try:
        client.get_collections()
        return client
    except Exception as exc:
        logger.error(
            "Qdrant server not reachable at %s:%d. Error: %s",
            settings.qdrant.host,
            settings.qdrant.port,
            exc,
        )
        raise ConnectionError(
            f"Could not connect to Qdrant server at {settings.qdrant.host}:{settings.qdrant.port}. "
            "Ensure the Qdrant Docker service is running."
        ) from exc


class QdrantVectorStore:
    """Manager class for Qdrant Vector Store indexing and point management."""

    def __init__(
        self,
        client: QdrantClient | None = None,
        collection_name: str | None = None,
    ) -> None:
        """Initializes QdrantVectorStore using the singleton client by default.

        Args:
            client (QdrantClient | None): Optional custom QdrantClient.
            collection_name (str | None): Custom collection name (defaults to settings.QDRANT_COLLECTION_NAME).
        """
        self.client = client or get_qdrant_client()
        self.collection_name = collection_name or settings.qdrant.collection_name or "code_chunks"

        self._ready = False

    def has_root(self, uid: int) -> bool:
        """Check the entire collection, including points orphaned by interrupted builds."""
        if not self.client.collection_exists(self.collection_name):
            return False
        return (
            self.client.count(
                self.collection_name,
                count_filter=Filter(must=[FieldCondition(key="project_id", match=MatchValue(value=uid))]),
                exact=True,
            ).count
            > 0
        )

    def ensure_collection(self, vector_size: int = 1024) -> None:
        """Create the collection and ensure the signed project filter is indexed."""
        if self._ready:
            return
        if not self.client.collection_exists(self.collection_name):
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
            )
        schema = self.client.get_collection(self.collection_name).payload_schema
        if "project_id" not in schema:
            self.client.create_payload_index(
                self.collection_name, field_name="project_id", field_schema=PayloadSchemaType.INTEGER, wait=True
            )
        elif schema["project_id"].data_type != PayloadSchemaType.INTEGER:
            raise ValueError("Qdrant project_id must use an integer index")
        self._ready = True

    def upsert_batch(
        self,
        batch: list[EnrichedNodeData],
        root: "ProjectNodeModel",
        vector_size: int = 1024,
    ) -> int:
        """Upserts a batch of EnrichedNodeData objects into Qdrant collection.

        Args:
            root: Graph owning all nodes of this batch.
            batch (list[EnrichedNodeData]): Enriched nodes containing embedding vectors and payload.
            vector_size (int): Vector dimension.

        Returns:
            int: Number of points successfully upserted.
        """
        if not batch:
            return 0

        if root.uid >= 0 or root.status != "BUILDING":
            raise ValueError("Vector writes require a temporary BUILDING root")
        self.ensure_collection(vector_size=vector_size)

        points: list[PointStruct] = []
        for item in batch:
            if not item.embedding:
                continue

            point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, item.node_id))

            payload = {
                "project_id": root.uid,
                "indexing_job_id": root.indexing_job_id,
                "workspace_id": item.workspace_id,
                "repo_id": item.repo_id,
                "node_id": item.node_id,
                "name": item.name,
                "kind": item.kind,
                "node_type": item.node_type,
                "file_path": item.file_path,
                "signature": item.signature,
                "docstring": item.docstring,
                "summary": item.summary,
                "identifiers": item.identifiers,
                "formatted_embed_text": item.formatted_embed_text,
            }

            points.append(
                PointStruct(
                    id=point_id,
                    vector=item.embedding,
                    payload=payload,
                )
            )

        if not points:
            return 0

        result = self.client.upsert(collection_name=self.collection_name, points=points, wait=True)
        if result.status != UpdateStatus.COMPLETED:
            raise RuntimeError(f"Qdrant upsert incomplete for graph {root.uid}: {result.status}")
        return len(points)
