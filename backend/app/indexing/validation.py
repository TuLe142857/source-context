"""Integrity checks on isolated graphs and their vector payloads."""

import logging
from itertools import batched

from neomodel import db

from app.engine.graph.files import StoredFile
from app.infra.qdrant import QdrantVectorStore

logger = logging.getLogger(__name__)


def validate_build(
    uid: int,
    files: dict[str, StoredFile],
    references: int,
    api: dict[str, int] | None,
    points: int,
) -> None:
    """Check source checksums and compare stored nodes and edges to stage results."""
    for file in files.values():
        file.source()
    rows, _ = db.cypher_query(
        """
        MATCH (p:Project {uid: $uid, status: 'BUILDING'})-[:INCLUDES]->(f:File)
        MATCH (n:Node {file_node_uid: f.uid})
        RETURN count(n),
            sum(COUNT { (n)<-[:DECLARE]-(f) } +
                COUNT { (n)<-[:PARENT_OF]-(parent:Node) WHERE parent.file_node_uid = f.uid }),
            sum(COUNT { (n)-[:REFERENCE_TO]->(target:Node)
                        WHERE EXISTS { (p)-[:INCLUDES]->(:File {uid: target.file_node_uid}) } }),
            count(CASE WHEN n:Function OR n:TypeDefinition THEN 1 END)
    """,
        {"uid": uid},
    )
    nodes, parents, refs, candidates = rows[0]
    if nodes != parents or refs != references or candidates != points:
        raise RuntimeError(
            f"Inconsistent graph {uid}: {nodes=} {parents=} {refs=} {references=} {candidates=} {points=}"
        )
    rows, _ = db.cypher_query(
        """
        MATCH (p:Project {uid: $uid, status: 'BUILDING'})-[:EXPOSES_API|HAS_API_CALL]->(a:Api)
        RETURN count(a), sum(COUNT { (a)<-[:HANDLES_API|MAKES_API_CALL]-(n:Node)
                                     WHERE EXISTS { (p)-[:INCLUDES]->(:File {uid: n.file_node_uid}) } })
    """,
        {"uid": uid},
    )
    if rows != [[(api or {}).get("detections", 0), (api or {}).get("anchored", 0)]]:
        raise RuntimeError(f"Inconsistent API map on root {uid}")
    logger.info("Verified root=%d files=%d nodes=%d references=%d points=%d", uid, len(files), nodes, refs, points)


def verify_points(
    store: QdrantVectorStore, workspace_id: int, repo_id: int, uid: int, job_id: int, expected: int
) -> None:
    """Check every point against its owning graph in bounded batches, including after recovery."""
    if store.count_points(uid) != expected:
        raise RuntimeError(f"Unexpected number of points for graph {uid}, expected {expected}")
    seen = 0
    for batch in batched(store.point_nodes(uid, workspace_id, repo_id), 512):
        rows, _ = db.cypher_query(
            """
            UNWIND $nodes AS node
            MATCH (n:Node {uid: node})
            MATCH (:Project {uid: $uid})-[:INCLUDES]->(:File {uid: n.file_node_uid})
            WHERE n:Function OR n:TypeDefinition
            RETURN count(n)
        """,
            {"uid": uid, "nodes": [node for node, _ in batch]},
        )
        if rows != [[len(batch)]] or any(job != job_id for _, job in batch):
            raise RuntimeError(f"Point ownership mismatch on graph {uid}")
        seen += len(batch)
    if seen != expected:
        raise RuntimeError(f"Wrong workspace or repo for graph {uid}")
