"""Store detected API nodes in Neo4j and anchor them on their UAST nodes."""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from typing import Any

from neomodel import db

from app.engine.graph.model import ApiEndpointNodeModel

from .context import ApiMapContext
from .handlers.api_handler import Detection

logger = logging.getLogger(__name__)

type AnchorKey = tuple[str, int, int, str]
"""``(path, start_byte, end_byte, node_type)``: endpoints hang on ``function``, calls on ``call``."""

_OWN = """
MATCH (p:Project {uid: $project_node_uid})
UNWIND $rows AS row
MATCH (a:Api {uid: row.api})
MERGE (p)-[:%s]->(a)
"""

_ANCHOR = """
UNWIND $rows AS row
MATCH (n:Node {uid: row.node})
MATCH (a:Api {uid: row.api})
MERGE (n)-[:%s]->(a)
"""

_FILE_ANCHORS = """
MATCH (:File {uid: $file_uid})-[:DECLARE]->()-[:PARENT_OF*0..]->(n:Node)
WHERE n:Function OR n:Call
RETURN DISTINCT n.uid, n.start_byte, n.end_byte, n.node_type
"""


def save_detections(
    ctx: ApiMapContext, project_node_uid: int, detections: list[Detection]
) -> None:
    """Save the API nodes, then connect them to their project node and to their anchors.

    The project node is a fresh graph built by the indexing job, so there are no API nodes of an
    earlier run to delete: they stay with the graph they belong to. Detections arrive with their
    deterministic identity as ``uid`` (used to merge duplicates); each node is given a random uid
    here, so API uids change on every run, like the uids of UAST nodes.
    """

    anchor_uids = _anchor_uids(ctx, detections)
    rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    unanchored = 0
    with db.transaction:
        for node, anchor in detections:
            node.uid = uuid.uuid4().hex
            node.save()
            endpoint = isinstance(node, ApiEndpointNodeModel)
            rows["EXPOSES_API" if endpoint else "HAS_API_CALL"].append(
                {"api": node.uid}
            )
            node_uid = None
            if anchor is not None:
                # an inline handler (`app.get("/x", (req, res) => ...)`) is no UAST Function:
                # the endpoint then hangs on the Call registering the route
                for node_type in ("function", "call") if endpoint else ("call",):
                    node_uid = node_uid or anchor_uids.get((*anchor, node_type))
            if node_uid is None:
                unanchored += 1
                continue
            rows["HANDLES_API" if endpoint else "MAKES_API_CALL"].append(
                {"api": node.uid, "node": node_uid}
            )
        for rel in ("EXPOSES_API", "HAS_API_CALL"):
            if rows[rel]:
                db.cypher_query(
                    _OWN % rel,
                    {"project_node_uid": project_node_uid, "rows": rows[rel]},
                )
        for rel in ("HANDLES_API", "MAKES_API_CALL"):
            if rows[rel]:
                db.cypher_query(_ANCHOR % rel, {"rows": rows[rel]})
    if unanchored:
        logger.info(
            "Project %s: %d API nodes without a UAST anchor", ctx.project_id, unanchored
        )


def _anchor_uids(
    ctx: ApiMapContext, detections: list[Detection]
) -> dict[AnchorKey, str]:
    """UAST uid of every anchor, read from the graph, one query per anchored file."""

    paths = {anchor[0] for _, anchor in detections if anchor is not None}
    result: dict[AnchorKey, str] = {}
    for path in paths:
        file_uid = ctx.file_uids.get(path)
        if file_uid is None:
            continue
        rows, _ = db.cypher_query(_FILE_ANCHORS, {"file_uid": file_uid})
        for uid, start_byte, end_byte, node_type in rows:
            result.setdefault((path, start_byte, end_byte, node_type), uid)
    return result
