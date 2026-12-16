"""Read exactly the file versions produced by one parse pass."""

import hashlib
from collections.abc import Iterator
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
    root_uid: int

    @classmethod
    def from_model(cls, file: FileNodeModel, root_uid: int) -> "StoredFile":
        """Keep only the path and storage identifiers from a saved file."""
        if not file.relative_path:
            raise ValueError(f"Missing relative path for file {file.uid}")
        return cls(file.relative_path, file.uid, file.source_code_key, root_uid)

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
            MATCH (p:Project {uid: $root_uid, status: 'BUILDING'})-[:INCLUDES]->(:File {uid: $uid})
            WHERE p.uid < 0
            OPTIONAL MATCH (node:Node {file_node_uid: $uid})<-[edge:DECLARE|PARENT_OF]-(parent)
            RETURN node, parent.uid ORDER BY edge.ordinal, node.start_byte, node.end_byte DESC
            """,
            {"uid": self.uid, "root_uid": self.root_uid},
            resolve_objects=True,
        )
        if not rows:
            raise ValueError(f"File {self.uid} is outside build {self.root_uid}")
        if rows[0][0] is None:
            return FileNodes([], {})
        by_uid = {node.uid: node for node, _ in rows}
        parents = {node.uid: by_uid[parent] for node, parent in rows if parent != self.uid}
        return FileNodes(list(by_uid.values()), parents)


def iter_build_files(root_uid: int, page_size: int = 500) -> Iterator[StoredFile]:
    """Page through files of one parse pass in stable project-relative path order."""
    if root_uid >= 0 or page_size <= 0:
        raise ValueError("Expected a temporary graph and a positive page size")
    after = ""
    while True:
        rows, _ = db.cypher_query(
            """
            MATCH (:Project {uid: $root_uid, status: 'BUILDING'})-[:INCLUDES]->(f:File)
            WHERE f.relative_path > $after
            RETURN f.relative_path, f.uid, f.source_code_key
            ORDER BY f.relative_path LIMIT $limit
            """,
            {"root_uid": root_uid, "after": after, "limit": page_size},
        )
        for path, uid, key in rows:
            yield StoredFile(path, uid, key, root_uid)
        if len(rows) < page_size:
            break
        after = rows[-1][0]
