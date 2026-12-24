"""Qdrant client singleton factory and vector store management module."""

import logging
import uuid
from collections.abc import Iterator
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

    @staticmethod
    def _scope(uid: int, workspace_id: int | None, repo_id: int | None) -> Filter:
        fields = {"project_id": uid, "workspace_id": workspace_id, "repo_id": repo_id}
        return Filter(
            must=[
                FieldCondition(key=key, match=MatchValue(value=value))
                for key, value in fields.items()
                if value is not None
            ]
        )

    def count_points(self, uid: int, workspace_id: int | None = None, repo_id: int | None = None) -> int:
        """Count points exactly, including before the first nonempty project."""
        if not self.client.collection_exists(self.collection_name):
            return 0
        return self.client.count(
            self.collection_name,
            count_filter=self._scope(uid, workspace_id, repo_id),
            exact=True,
        ).count

    def has_root(self, uid: int) -> bool:
        """Check the entire collection, including orphaned points."""
        return self.count_points(uid) > 0

    def delete_root_points(self, uid: int) -> None:
        """Remove a nonempty negative graph's points and confirm deletion before graph cleanup."""
        if type(uid) is not int or uid >= 0:
            raise ValueError("Garbage collection requires a negative graph UID")
        result = self.client.delete(
            self.collection_name, points_selector=self._scope(uid, None, None), wait=True, timeout=60
        )
        if result.status != UpdateStatus.COMPLETED or self.has_root(uid):
            raise RuntimeError(f"Incomplete vector deletion for root {uid}")

    def move_points(self, workspace_id: int, repo_id: int, source: int, target: int, expected: int) -> None:
        """Relabel a complete payload group in place, refusing mixed or reused destinations."""
        if source * target >= 0 or self.has_root(target):
            raise ValueError(f"Invalid or occupied vector destination {target}")
        if self.count_points(source, workspace_id, repo_id) != expected or self.count_points(source) != expected:
            raise RuntimeError(f"Unexpected source point count for graph {source}")
        if expected:
            result = self.client.set_payload(
                self.collection_name,
                payload={"project_id": target},
                points=self._scope(source, workspace_id, repo_id),
                wait=True,
            )
            if result.status != UpdateStatus.COMPLETED:
                raise RuntimeError(f"Unconfirmed vector move {source} -> {target}")
        if self.has_root(source) or self.count_points(target, workspace_id, repo_id) != expected:
            raise RuntimeError(f"Incomplete vector move {source} -> {target}")

    def point_nodes(self, uid: int, workspace_id: int, repo_id: int) -> Iterator[tuple[str, int]]:
        """Stream node and job IDs for cross-store reconciliation."""
        if not self.client.collection_exists(self.collection_name):
            return
        offset = None
        while True:
            points, offset = self.client.scroll(
                self.collection_name,
                scroll_filter=self._scope(uid, workspace_id, repo_id),
                limit=512,
                offset=offset,
                with_payload=["node_id", "indexing_job_id"],
                with_vectors=False,
            )
            for point in points:
                payload = point.payload or {}
                node = payload.get("node_id")
                job = payload.get("indexing_job_id")
                if (
                    not isinstance(node, str)
                    or type(job) is not int
                    or str(point.id) != str(uuid.uuid5(uuid.NAMESPACE_DNS, node))
                ):
                    raise ValueError(f"Invalid point identity for graph {uid}")
                yield node, job
            if offset is None:
                return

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
