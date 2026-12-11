"""Delete project graphs no reader can see any more.

``project_build`` never deletes: a graph replaced by a newer one becomes ``retired``, the graph
of a failed job becomes ``failed``. Both keep a negative ``uid``, so no reader reaches them, and
this module removes them with everything under them:

    Project -INCLUDES-> File -DECLARE-> Node -PARENT_OF*-> Node      (REFERENCE_TO between Nodes)
    Project -EXPOSES_API|HAS_API_CALL-> Api <-HANDLES_API|MAKES_API_CALL- Node

Every edge stays inside one graph, so deleting a graph never touches another one.

Deletion goes in batches (``CALL { ... } IN TRANSACTIONS``), so a large project never makes one
huge transaction: Nodes first, then API nodes, then Files, and the Project node last. A run cut
short leaves the Project node with its status, and the next run picks it up again.

These queries need auto-commit transactions: never call them inside ``db.transaction``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta

from neomodel import db

from .model import ProjectGraphStatus
from .project_build import now_timestamp

logger = logging.getLogger(__name__)

RETIRED_GRACE = timedelta(minutes=10)
"""A retired graph is kept this long: requests that started before the swap may still read it.
Hard-coded for now, to move to ``Settings``."""

BATCH_SIZE = 10_000
"""Nodes deleted per inner transaction."""

_COLLECTABLE = [ProjectGraphStatus.RETIRED.value, ProjectGraphStatus.FAILED.value]

_FIND = """
MATCH (p:Project)
WHERE p.uid < 0
  AND (p.status = $failed OR (p.status = $retired AND p.retired_at < $retired_before))
RETURN p.uid
ORDER BY coalesce(p.retired_at, p.failed_at, p.started_at)
"""
"""Graphs to delete, oldest first. ``uid < 0`` guards the graphs in use whatever their status."""

_GRAPH = """
MATCH (p:Project {uid: $uid})
WHERE p.uid < 0 AND p.status IN $statuses
"""
"""Start of every deletion query: the graph, only while it is still collectable."""

_SUMMARY = (
    _GRAPH
    + """
OPTIONAL MATCH (p)-[:INCLUDES]->(f:File)
WITH p, count(f) AS files
OPTIONAL MATCH (p)-[:EXPOSES_API|HAS_API_CALL]->(a:Api)
RETURN p.project_id, p.status, files, count(a)
"""
)

_DELETE_NODES = (
    _GRAPH
    + """
MATCH (p)-[:INCLUDES]->(f:File)
MATCH (n:Node {file_node_uid: f.uid})
CALL { WITH n DETACH DELETE n } IN TRANSACTIONS OF $batch_size ROWS
"""
)

_DELETE_APIS = (
    _GRAPH
    + """
MATCH (p)-[:EXPOSES_API|HAS_API_CALL]->(a:Api)
CALL { WITH a DETACH DELETE a } IN TRANSACTIONS OF $batch_size ROWS
"""
)

_DELETE_FILES = (
    _GRAPH
    + """
MATCH (p)-[:INCLUDES]->(f:File)
CALL { WITH f DETACH DELETE f } IN TRANSACTIONS OF $batch_size ROWS
"""
)

_DELETE_PROJECT = _GRAPH + "DETACH DELETE p"


def find_finished_graphs(retired_grace: timedelta = RETIRED_GRACE) -> list[int]:
    """``uid`` of the graphs to delete: ``failed`` ones, and ``retired`` ones older than the grace.

    Args:
        retired_grace: How long a retired graph is kept.

    Returns:
        Negative ``uid`` of the ``ProjectNodeModel`` of each graph, oldest first.
    """

    rows, _ = db.cypher_query(
        _FIND,
        {
            "failed": ProjectGraphStatus.FAILED.value,
            "retired": ProjectGraphStatus.RETIRED.value,
            "retired_before": now_timestamp() - retired_grace.total_seconds(),
        },
    )
    return [uid for (uid,) in rows]


def delete_project_graph(uid: int) -> bool:
    """Delete one ``retired`` or ``failed`` graph and everything under it, in batches.

    Args:
        uid: Negative ``uid`` of the graph's ``ProjectNodeModel``.

    Returns:
        ``False`` when the graph is gone or no longer collectable, ``True`` once deleted.
    """

    params = {"uid": uid, "statuses": _COLLECTABLE, "batch_size": BATCH_SIZE}
    rows, _ = db.cypher_query(_SUMMARY, params)
    if not rows:
        return False
    project_id, status, files, apis = rows[0]
    logger.info(
        "GC: deleting %s graph %d of project %s (%d files, %d API nodes)",
        status,
        uid,
        project_id,
        files,
        apis,
    )
    for query in (_DELETE_NODES, _DELETE_APIS, _DELETE_FILES, _DELETE_PROJECT):
        db.cypher_query(query, params)
    return True


def collect_finished_graphs(
    on_progress: Callable[[], object] | None = None,
    retired_grace: timedelta = RETIRED_GRACE,
) -> int:
    """Delete every ``failed`` graph, and every ``retired`` one older than the grace.

    A graph that fails to delete is logged and skipped; the next run retries it.

    Args:
        on_progress: Called after each graph, e.g. to extend a lock.
        retired_grace: How long a retired graph is kept.

    Returns:
        How many graphs were deleted.
    """

    uids = find_finished_graphs(retired_grace)
    logger.info("GC: %d project graphs to delete", len(uids))
    deleted = 0
    for uid in uids:
        try:
            deleted += delete_project_graph(uid)
        except Exception:
            logger.exception("GC: cannot delete graph %d, will retry next run", uid)
        if on_progress is not None:
            on_progress()
    logger.info("GC: %d of %d project graphs deleted", deleted, len(uids))
    return deleted
