"""Persist one complete file and its ordered hierarchy in one graph transaction."""

import io
from collections import defaultdict
from collections.abc import Iterator
from itertools import batched
from pathlib import Path
from typing import Any

from neomodel import db

from app.core.config import settings
from app.engine.parser.uast import (
    ContainerNode,
    UASTNode,
)
from app.infra.s3 import get_s3_client

from .files import build_source_code_key
from .model import (
    FileNodeModel,
    ProjectNodeModel,
    get_model_cls_for_uast_node,
)

SOURCE_CODE_CONTENT_TYPE = "text/plain; charset=utf-8"


def save_file_node(
    uast_root: UASTNode,
    root_uid: int,
    source_bytes: bytes | None = None,
) -> FileNodeModel:
    """

    Args:
        uast_root: UAST container node for one source file (`kind == "file"`).
        root_uid: Negative UID of the graph under construction.
        source_bytes: source file as bytes or none. Only upload file if bytes is not None or empty.
            The S3 key is the SHA-256 of the bytes, so identical files share one object.
            The object is uploaded every time, even if it exists, to refresh its
            ``LastModified``: garbage collection keeps recently modified objects.
    Returns:
        The persisted `FileNodeModel` for this file.

    Raises:
        ValueError: If `uast_root.kind` is not `"file"`.
    """
    if root_uid >= 0:
        raise ValueError("Writes require a negative graph UID")
    if not isinstance(uast_root, ContainerNode):
        raise ValueError("Expected `ContainerNode` for `uast_root`")

    if uast_root.kind != "file":
        raise ValueError(f"build_graph_for_file expects a container node with kind='file', got kind={uast_root.kind!r}")

    if (source_bytes is not None) and (len(source_bytes) > 0):
        source_code_key = build_source_code_key(source_bytes)

        source_byte_io = io.BytesIO(source_bytes)
        s3_client = get_s3_client()
        s3_client.upload_fileobj(
            Fileobj=source_byte_io,
            Bucket=settings.s3.bucket,
            Key=source_code_key,
            ExtraArgs={"ContentType": SOURCE_CODE_CONTENT_TYPE},
        )
    else:
        source_code_key = None

    with db.transaction:
        project_node: ProjectNodeModel = ProjectNodeModel.nodes.get(uid=root_uid, status="BUILDING")

        file_node: FileNodeModel = FileNodeModel(
            uid=uast_root.id,
            name=Path(uast_root.path).name if uast_root.path else uast_root.name,
            relative_path=uast_root.path,
            source_code_key=source_code_key,
        ).save()
        project_node.files.connect(file_node)
        for batch in batched(enumerate(iter_nodes(uast_root)), 500):
            _save_batch(file_node.uid, batch)

    return file_node


def iter_nodes(root: UASTNode) -> Iterator[tuple[UASTNode, str]]:
    """Yield declarations in preorder with their file or parent node UID."""
    for child in root.children:
        yield child, root.id
        yield from iter_nodes(child)


def _write(query: str, rows: list[dict[str, Any]]) -> None:
    result, _ = db.cypher_query(query, {"rows": rows})
    if result != [[len(rows)]]:
        raise RuntimeError(f"Expected {len(rows)} graph writes, got {result}")


def _save_batch(file_uid: str, batch: tuple[tuple[int, tuple[UASTNode, str]], ...]) -> None:
    """Create typed nodes before linking children to parents in this or an earlier batch."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    declarations: list[dict[str, Any]] = []
    children: list[dict[str, Any]] = []
    for ordinal, (node, parent) in batch:
        model = get_model_cls_for_uast_node(node)
        properties = model.extract_kwargs(node)
        properties["file_node_uid"] = file_uid
        labels = ":".join(model.inherited_labels())
        groups[labels].append(model.deflate(properties, skip_empty=True))
        edges = declarations if parent == file_uid else children
        edges.append({"parent": parent, "child": node.id, "ordinal": ordinal})

    for labels, rows in groups.items():
        _write(f"UNWIND $rows AS row CREATE (n:{labels}) SET n = row RETURN count(n)", rows)
    if declarations:
        _write(
            """
            UNWIND $rows AS row
            MATCH (f:File {uid: row.parent}), (child:Node {uid: row.child})
            CREATE (f)-[:DECLARE {ordinal: row.ordinal}]->(child) RETURN count(child)
        """,
            declarations,
        )
    if children:
        _write(
            """
            UNWIND $rows AS row
            MATCH (parent:Node {uid: row.parent}), (child:Node {uid: row.child})
            CREATE (parent)-[:PARENT_OF {ordinal: row.ordinal}]->(child) RETURN count(child)
        """,
            children,
        )
