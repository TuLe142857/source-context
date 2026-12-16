"""Read exactly the file versions produced by one parse pass."""

import hashlib
from contextlib import closing
from dataclasses import dataclass

from neomodel import db

from app.core.config import settings
from app.infra.s3 import get_s3_client

from .model import FileNodeModel, UASTNodeModel


def build_source_code_key(source_bytes: bytes) -> str:
    """Return the S3 key ``source_code_file/sha256/<hex>`` of the source bytes."""
    return f"source_code_file/sha256/{hashlib.sha256(source_bytes).hexdigest()}"


@dataclass(slots=True)
class FileNodes:
    """Persisted declarations in preorder and their direct parents within the file."""

    nodes: list[UASTNodeModel]
    parents: dict[str, UASTNodeModel]


@dataclass(frozen=True, slots=True)
class StoredFile:
    """Small reference to an immutable source object and the matching graph file."""

    path: str
    uid: str
    source_key: str | None

    @classmethod
    def from_model(cls, file: FileNodeModel) -> "StoredFile":
        """Keep only the path and storage identifiers from a saved file."""
        if not file.relative_path:
            raise ValueError(f"Missing relative path for file {file.uid}")
        return cls(file.relative_path, file.uid, file.source_code_key)

    def source(self) -> bytes:
        """Read a content-addressed source object, including the empty file case."""
        if self.source_key is None:
            return b""
        result = get_s3_client().get_object(Bucket=settings.s3.bucket, Key=self.source_key)
        with closing(result["Body"]) as body:
            data = body.read()
        if build_source_code_key(data) != self.source_key:
            raise ValueError(f"Source checksum mismatch for {self.path}")
        return data

    def read_nodes(self) -> FileNodes:
        """Load one file without following references into another graph."""
        rows, _ = db.cypher_query(
            """
            MATCH (node:Node {file_node_uid: $uid})<-[edge:DECLARE|PARENT_OF]-(parent)
            RETURN node, parent.uid ORDER BY edge.ordinal, node.start_byte, node.end_byte DESC
            """,
            {"uid": self.uid},
            resolve_objects=True,
        )
        by_uid = {node.uid: node for node, _ in rows}
        parents = {node.uid: by_uid[parent] for node, parent in rows if parent != self.uid}
        return FileNodes(list(by_uid.values()), parents)
