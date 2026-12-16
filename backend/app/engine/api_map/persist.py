"""Store detected API nodes in Neo4j and anchor them on their UAST nodes."""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any
from uuid import uuid4

from neomodel import db

from app.engine.graph.model import ApiEndpointNodeModel

from .context import ApiMapContext
from .handlers.api_handler import Detection

logger = logging.getLogger(__name__)

type AnchorKey = tuple[str, int, int, str]
"""``(path, start_byte, end_byte, node_type)``: endpoints hang on ``function``, calls on ``call``."""

_DELETE = """
MATCH (p:Project {uid: $root_uid, status: 'BUILDING'})
WHERE p.uid < 0
OPTIONAL MATCH (p)-[:EXPOSES_API|HAS_API_CALL]->(a:Api)
DETACH DELETE a
RETURN count(DISTINCT p)
"""

_OWN = """
MATCH (p:Project {uid: $root_uid, status: 'BUILDING'})
UNWIND $rows AS row
MATCH (a:Api {uid: row.api})
WHERE a.file_node_uid IS NULL OR EXISTS { MATCH (p)-[:INCLUDES]->(:File {uid: a.file_node_uid}) }
MERGE (p)-[:%s]->(a)
RETURN count(a)
"""

_ANCHOR = """
UNWIND $rows AS row
MATCH (n:Node {uid: row.node})
MATCH (p:Project {uid: $root_uid, status: 'BUILDING'})-[:INCLUDES]->(:File {uid: n.file_node_uid})
MATCH (p)-[:EXPOSES_API|HAS_API_CALL]->(a:Api {uid: row.api})
MERGE (n)-[:%s]->(a)
RETURN count(a)
"""

_FILE_ANCHORS = """
MATCH (:Project {uid: $root_uid, status: 'BUILDING'})-[:INCLUDES]->(:File {uid: $file_uid})
MATCH (n:Node {file_node_uid: $file_uid})
WHERE n:Function OR n:Call
RETURN DISTINCT n.uid, n.start_byte, n.end_byte, n.node_type
"""


def save_detections(ctx: ApiMapContext, detections: list[Detection], root_uid: int) -> int:
    """Replace one BUILDING root's API map and return the number without a code anchor.

    Assign IDs before the transaction so a retry with the same detections reuses
    them. A fresh detection pass starts with unsaved nodes and gets new IDs.
    """
    if any(file.root_uid != root_uid for file in ctx.files.values()):
        raise ValueError("API files must belong to the target graph")
    for node, _ in detections:
        if ctx.project_id <= 0 or node.project_id != ctx.project_id:
            raise ValueError("API project ID must match the SQL project")
        if not node.uid:
            node.uid = str(uuid4())
    anchor_uids = _anchor_uids(ctx, detections)
    rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    unanchored = 0
    with db.transaction:
        deleted, _ = db.cypher_query(_DELETE, {"root_uid": root_uid})
        if deleted != [[1]]:
            raise ValueError(f"Not a writable root: {root_uid}")
        for node, anchor in detections:
            # Write from the detection's properties so a retry is independent of
            # any Neo4j element ID assigned by an earlier submission.
            type(node)(**node.__properties__).save()
            endpoint = isinstance(node, ApiEndpointNodeModel)
            rows["EXPOSES_API" if endpoint else "HAS_API_CALL"].append({"api": node.uid})
            node_uid = None
            if anchor is not None:
                # an inline handler (`app.get("/x", (req, res) => ...)`) is no UAST Function:
                # the endpoint then hangs on the Call registering the route
                for node_type in ("function", "call") if endpoint else ("call",):
                    node_uid = node_uid or anchor_uids.get((*anchor, node_type))
            if node_uid is None:
                unanchored += 1
                continue
            rows["HANDLES_API" if endpoint else "MAKES_API_CALL"].append({"api": node.uid, "node": node_uid})
        for query, relations in ((_OWN, ("EXPOSES_API", "HAS_API_CALL")), (_ANCHOR, ("HANDLES_API", "MAKES_API_CALL"))):
            for rel in relations:
                if rows[rel]:
                    result, _ = db.cypher_query(query % rel, {"root_uid": root_uid, "rows": rows[rel]})
                    if result != [[len(rows[rel])]]:
                        raise ValueError(f"Invalid API ownership for {rel} on graph {root_uid}")
    if unanchored:
        logger.info("Project %s: %d API nodes without a UAST anchor", ctx.project_id, unanchored)
    return unanchored


def _anchor_uids(ctx: ApiMapContext, detections: list[Detection]) -> dict[AnchorKey, str]:
    """Resolve anchor spans only in the files saved by this run."""
    paths = {anchor[0] for _, anchor in detections if anchor is not None}
    result: dict[AnchorKey, str] = {}
    for path in paths:
        file_uid = ctx.file_uids.get(path)
        if file_uid is None:
            continue
        rows, _ = db.cypher_query(_FILE_ANCHORS, {"file_uid": file_uid, "root_uid": ctx.files[path].root_uid})
        for uid, start_byte, end_byte, node_type in rows:
            result.setdefault((path, start_byte, end_byte, node_type), uid)
    return result
