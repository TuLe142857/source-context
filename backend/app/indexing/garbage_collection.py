"""Collect obsolete graph versions without traversing other projects or shared source objects."""

import logging
from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from time import perf_counter, time

from neo4j import Query, Session
from neo4j.exceptions import DriverError, Neo4jError
from qdrant_client.http.exceptions import ApiException
from redis.exceptions import RedisError
from redis.lock import Lock
from sqlalchemy import Connection, create_engine, select
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.engine.graph.model import RootStatus
from app.enums import IndexingJobStatus
from app.indexing.pipeline import PUBLISH_PROGRESS
from app.infra.neo4j import neo4j_driver
from app.infra.qdrant import QdrantVectorStore
from app.model.indexing_job import IndexingJob

logger = logging.getLogger(__name__)

_BATCH_SIZE = 500
_QUERY_TIMEOUT = 60

_PAGE = """
MATCH (p:Project)
WHERE p.uid < $before AND p.uid IS :: INTEGER
RETURN p.uid, elementId(p), p.status,
       CASE p.status WHEN 'FAILED' THEN p.failed_at WHEN 'RETIRED' THEN p.retired_at END
ORDER BY p.uid DESC LIMIT $limit
"""

# Recheck identity and exclusive ownership even when resuming a partially deleted graph.
_ROOT = """
MATCH (p:Project {uid: $uid, status: $status})
WHERE p.uid < 0 AND elementId(p) = $element
  AND ((p.status = 'FAILED' AND p.failed_at = $timestamp)
    OR (p.status = 'RETIRED' AND p.retired_at = $timestamp))
  AND NOT EXISTS {
    MATCH (p)-[:INCLUDES]->(f:File)
    WHERE f.uid IS NULL OR EXISTS { MATCH (other:Project)-[:INCLUDES]->(f) WHERE other <> p }
  }
  AND NOT EXISTS {
    MATCH (p)-[:EXPOSES_API|HAS_API_CALL]->(a:Api)<-[:EXPOSES_API|HAS_API_CALL]-(other:Project)
    WHERE other <> p
  }
"""

# Keep file IDs available until the last UAST node is gone, including nodes whose
# parent edges disappeared in a previous batch. API anchors are optional.
_CHILDREN = {
    "nodes": """
        MATCH (p)-[:INCLUDES]->(f:File)
        MATCH (child:Node {file_node_uid: f.uid})
    """,
    "apis": "MATCH (p)-[:EXPOSES_API|HAS_API_CALL]->(child:Api)",
    "files": "MATCH (p)-[:INCLUDES]->(child:File)",
}


@dataclass(frozen=True)
class _Root:
    uid: int
    element: str
    status: str
    timestamp: float


def _candidates(session: Session, lock: Lock) -> Iterator[_Root]:
    before = 0
    while True:
        lock.reacquire()
        page = session.run(Query(_PAGE, timeout=_QUERY_TIMEOUT), before=before, limit=_BATCH_SIZE).values()
        for uid, element, status, timestamp in page:
            if status not in (RootStatus.RETIRED, RootStatus.FAILED):
                logger.info("GC skipped root=%d status=%s", uid, status)
                continue
            if type(timestamp) not in (int, float) or not 0 < timestamp <= time():
                logger.warning("GC skipped root=%d status=%s invalid lifecycle timestamp", uid, status)
                continue
            yield _Root(uid, element, status, timestamp)
        if len(page) < _BATCH_SIZE:
            return
        before = page[-1][0]


def _pending_publication(sql: Connection) -> bool:
    # A retired graph carries the OLD job ID. A newer job may still need it for
    # reconciliation, including when the same SQL job was reused for a force run.
    pending = select(IndexingJob.id).where(
        IndexingJob.status == IndexingJobStatus.PROCESSING,
        IndexingJob.progress_pct == PUBLISH_PROGRESS,
    )
    return bool(sql.scalar(select(pending.exists())))


def _checked_query(session: Session, root: _Root, statement: str) -> int:
    row = session.run(Query(_ROOT + statement, timeout=_QUERY_TIMEOUT), **asdict(root), limit=_BATCH_SIZE).single()
    if row is None:
        raise RuntimeError(f"Root {root.uid} changed, has shared children or still has relationships")
    return int(row[0])


def _delete_batch(session: Session, root: _Root, phase: str) -> int:
    statement = f"""
        CALL (p) {{
            {_CHILDREN[phase]}
            WITH child LIMIT $limit
            DETACH DELETE child
            RETURN count(*) AS deleted
        }}
        RETURN deleted
    """
    return _checked_query(session, root, statement)


def collect_garbage(lock: Lock) -> None:
    """Delete confirmed FAILED and RETIRED roots under a renewable, token-checked Redis lock."""
    start = perf_counter()
    totals: Counter[str] = Counter()
    store = QdrantVectorStore()
    engine = create_engine(settings.postgres.database_url, poolclass=NullPool, isolation_level="AUTOCOMMIT")
    with engine.connect() as sql, neo4j_driver.session() as session:
        for root in _candidates(session, lock):
            if root.status == RootStatus.RETIRED and _pending_publication(sql):
                logger.info("GC skipped root=%d pending publication at %d%%", root.uid, PUBLISH_PROGRESS)
                totals["deferred"] += 1
                continue
            phase = "count points"
            deleted: Counter[str] = Counter()
            try:
                points = store.count_points(root.uid)
                phase = "ownership"
                _checked_query(session, root, "RETURN 1")
                if points:
                    phase = "points"
                    lock.reacquire()
                    store.delete_root_points(root.uid)
                    deleted[phase] = points
                for phase in _CHILDREN:
                    while True:
                        lock.reacquire()
                        count = _delete_batch(session, root, phase)
                        deleted[phase] += count
                        if not count:
                            break
                phase = "roots"
                lock.reacquire()
                deleted[phase] = _checked_query(session, root, "WITH p WHERE NOT (p)--() DELETE p RETURN 1")
            except RedisError:
                logger.exception("GC lost lock root=%d phase=%s deleted=%s", root.uid, phase, dict(deleted))
                raise
            except (DriverError, Neo4jError, ApiException, OSError, RuntimeError, ValueError):
                # Isolate failures to this root. Independent roots can still be collected.
                totals["errors"] += 1
                logger.exception("GC failed root=%d phase=%s deleted=%s", root.uid, phase, dict(deleted))
            else:
                logger.info("GC root=%d status=%s deleted=%s", root.uid, root.status, dict(deleted))
            totals.update(deleted)
    logger.info("GC finished seconds=%.3f totals=%s", perf_counter() - start, dict(totals))
    if totals["errors"]:
        raise RuntimeError(f"GC failed for {totals['errors']} root(s), see worker log")
