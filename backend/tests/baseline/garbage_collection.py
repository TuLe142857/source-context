"""Run destructive GC scenarios only against disposable stores from test_baseline."""

import os
from datetime import UTC, datetime, timedelta
from time import time
from typing import Any
from unittest.mock import patch
from uuid import NAMESPACE_DNS, uuid4, uuid5

import pytest
from celery.beat import Scheduler  # type: ignore[import-untyped]
from celery.contrib.testing.worker import start_worker  # type: ignore[import-untyped]
from neomodel import db
from qdrant_client.models import PointStruct, UpdateResult, UpdateStatus
from redis.exceptions import LockNotOwnedError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings
from app.engine.graph.init_db import ensure_neo4j_schema
from app.enums import IndexingJobStatus
from app.indexing import garbage_collection as gc
from app.infra.qdrant import QdrantVectorStore
from app.infra.redis import get_redis_sync_client
from app.model import IndexingJob, Repository, User, Workspace
from app.model.base import Base
from app.tasks.garbage_collecting import LOCK_KEY, collect_garbage_task
from app.worker import celery_worker

_MIDNIGHT = datetime(2026, 12, 16, tzinfo=UTC)


def _schedule() -> None:
    entry = celery_worker.conf.beat_schedule["collect_garbage_task"]
    assert entry["task"] == collect_garbage_task.name == "collect_garbage_task"
    assert entry["task"] in celery_worker.tasks
    assert celery_worker.conf.timezone == "UTC"
    schedule = entry["schedule"]
    with patch.object(schedule, "nowfun", return_value=_MIDNIGHT):
        assert schedule.is_due(_MIDNIGHT - timedelta(days=1)).is_due
        assert schedule.is_due(_MIDNIGHT).next == 86400
    with patch.object(schedule, "nowfun", return_value=_MIDNIGHT + timedelta(minutes=1)):
        assert not schedule.is_due(_MIDNIGHT).is_due


def _beat_delivery() -> None:
    scheduler = Scheduler(app=celery_worker)
    entry = scheduler.schedule["collect_garbage_task"]
    entry.last_run_at = _MIDNIGHT - timedelta(days=1)
    task_id = str(uuid4())
    entry.options = {**entry.options, "task_id": task_id}
    with start_worker(celery_worker, perform_ping_check=False, loglevel="INFO"):
        with patch.object(entry.schedule, "nowfun", return_value=_MIDNIGHT):
            assert scheduler.tick() == 0
        with patch.object(entry.schedule, "nowfun", return_value=_MIDNIGHT + timedelta(minutes=1)):
            assert scheduler.tick() > 0
        celery_worker.AsyncResult(task_id).get(timeout=60)


def _seed(store: QdrantVectorStore, uid: int, status: str, nodes: int = 2, *, stamped: bool = True) -> None:
    stamp = time() if stamped else None
    db.cypher_query(
        """
        CREATE (p:Project {uid: $uid, status: $status, indexing_job_id: 101, commit_hash: 'same'})
        SET p.retired_at = CASE WHEN $status = 'RETIRED' THEN $stamp END,
            p.failed_at = CASE WHEN $status = 'FAILED' THEN $stamp END
        CREATE (p)-[:INCLUDES]->(f:File {uid: $file, source_code_key: 'shared'})
        CREATE (p)-[:EXPOSES_API]->(a:Api:ApiEndpoint {uid: $endpoint, project_id: 1})
        CREATE (p)-[:HAS_API_CALL]->(:Api:ApiCall {uid: $call, project_id: 1})
        CREATE (f)-[:DECLARE]->(n:Node {uid: $id, file_node_uid: f.uid})-[:HANDLES_API]->(a)
        WITH f, n
        UNWIND range(2, $nodes) AS i
        CREATE (n)-[:PARENT_OF]->(:Node {uid: f.uid + toString(i), file_node_uid: f.uid})
    """,
        {
            "uid": uid,
            "status": status,
            "stamp": stamp,
            "nodes": nodes,
            "file": f"f{uid}/",
            "endpoint": f"e{uid}",
            "call": f"c{uid}",
            "id": f"n{uid}",
        },
    )
    store.client.upsert(
        store.collection_name,
        points=[
            PointStruct(
                id=str(uuid5(NAMESPACE_DNS, f"n{uid}")),
                vector=[1.0, 0.0],
                payload={"project_id": uid, "indexing_job_id": 101, "node_id": f"n{uid}"},
            )
        ],
        wait=True,
    )


def _counts(store: QdrantVectorStore, uid: int) -> list[int]:
    # Independent lookups also find leftovers with missing ownership edges.
    rows, _ = db.cypher_query(
        """
        RETURN COUNT { (:Project {uid: $uid}) }, COUNT { (:File {uid: $file}) },
               COUNT { (a:Api) WHERE a.uid IN $apis }, COUNT { (:Node {file_node_uid: $file}) }
    """,
        {"uid": uid, "file": f"f{uid}/", "apis": [f"c{uid}", f"e{uid}"]},
    )
    return [*rows[0], store.count_points(uid)]


def _active_snapshot(store: QdrantVectorStore) -> tuple[Any, Any]:
    rows, _ = db.cypher_query("""
        MATCH (p:Project {uid: 1})-[r:INCLUDES|HAS_API_CALL|EXPOSES_API]->(owned)
        OPTIONAL MATCH (owned)-[:DECLARE|PARENT_OF*1..]->(n:Node)
        OPTIONAL MATCH (n)-[:HANDLES_API]->(a:Api)
        RETURN elementId(p), properties(p), type(r), properties(owned), properties(n), a.uid
        ORDER BY owned.uid, n.uid
    """)
    points = store.client.retrieve(store.collection_name, [str(uuid5(NAMESPACE_DNS, "n1"))], with_vectors=True)
    return rows, points


def _eligibility(store: QdrantVectorStore) -> None:
    engine = create_engine(settings.postgres.database_url)
    Base.metadata.create_all(engine)
    db.cypher_query("CREATE (:Project {uid: -99, status: 'FAILED', failed_at: $now})", {"now": time()})
    collect_garbage_task()
    assert _counts(store, -99) == [0] * 5  # collection has not been created yet
    store.ensure_collection(2)
    for uid in (0, 1):
        with pytest.raises(ValueError):
            store.delete_root_points(uid)
    _seed(store, 1, "ACTIVE")
    snapshot = _active_snapshot(store)
    for uid, status in [(2, "FAILED"), (0, "RETIRED"), (-1, "ACTIVE"), (-2, "BUILDING"), (-3, "PUBLISHING")]:
        _seed(store, uid, status)
    _seed(store, -4, "RETIRED", stamped=False)
    _seed(store, -5, "FAILED", stamped=False)
    _seed(store, -6, "RETIRED", nodes=507)
    _seed(store, -7, "FAILED")
    db.cypher_query("CREATE (:Project {uid: -8})")
    with Session(engine) as sql:
        owner = User(username="owner", email="gc@example.org", hashed_password="fixture")
        workspace = Workspace(owner=owner, workspace_name="gc")
        repo = Repository(
            workspace=workspace, name="repo", git_url="fixture", branch_name="main", head_commit_sha="new"
        )
        job = IndexingJob(repository=repo, commit_sha="new", status=IndexingJobStatus.PROCESSING, progress_pct=95)
        sql.add(job)
        sql.commit()
        collect_garbage_task()
        assert _counts(store, -6) == [1, 1, 2, 507, 1]
        assert _counts(store, -7) == [0] * 5
        sql.delete(workspace)
        sql.commit()
    engine.dispose()

    redis = get_redis_sync_client()
    with redis.lock(LOCK_KEY, timeout=60):
        collect_garbage_task()
        assert _counts(store, -6) == [1, 1, 2, 507, 1]
    _beat_delivery()
    assert _counts(store, -6) == [0] * 5
    assert _counts(store, -8) == [1, 0, 0, 0, 0]
    for uid in [0, 1, 2, -1, -2, -3, -4, -5]:
        assert _counts(store, uid) == [1, 1, 2, 2, 1]
    assert _active_snapshot(store) == snapshot
    print("GC eligibility, shared SHA/job, SQL cascade, overlapping lock and Redis delivery passed")


def _retry(store: QdrantVectorStore) -> None:
    snapshot = _active_snapshot(store)
    original = gc._delete_batch
    for uid, phase, expected in [
        (-11, "nodes", [1, 1, 2, 2, 0]),
        (-12, "apis", [1, 1, 2, 0, 0]),
        (-13, "files", [1, 1, 0, 0, 0]),
        (-14, "roots", [1, 0, 0, 0, 0]),
    ]:
        _seed(store, uid, "FAILED")

        def interrupted(*args: Any, stop: str = phase) -> int:
            if args[-1] == stop:
                raise RuntimeError("fixture interruption")
            result = original(*args)
            if stop == "roots" and args[-1] == "files":
                raise RuntimeError("fixture before root")
            return result

        with patch.object(gc, "_delete_batch", interrupted), pytest.raises(RuntimeError, match="GC failed"):
            collect_garbage_task()
        assert _counts(store, uid) == expected
        collect_garbage_task()
        collect_garbage_task()
        assert _counts(store, uid) == [0] * 5
        assert _active_snapshot(store) == snapshot
    print("GC retries at every graph phase passed")


def _guards(store: QdrantVectorStore) -> None:
    redis = get_redis_sync_client()
    snapshot = _active_snapshot(store)
    _seed(store, -15, "RETIRED", nodes=501)
    with (
        patch.object(store.client, "delete", side_effect=ConnectionError("fixture Qdrant outage")),
        pytest.raises(RuntimeError, match="GC failed"),
    ):
        collect_garbage_task()
    assert _counts(store, -15) == [1, 1, 2, 501, 1]
    for status in (UpdateStatus.ACKNOWLEDGED, UpdateStatus.COMPLETED):
        # An acknowledgement is insufficient, and even a completed write must leave no points.
        with (
            patch.object(store.client, "delete", return_value=UpdateResult(operation_id=1, status=status)),
            pytest.raises(RuntimeError, match="GC failed"),
        ):
            collect_garbage_task()
        assert _counts(store, -15) == [1, 1, 2, 501, 1]
    original = gc._delete_batch

    def lose_lock(*args: Any) -> int:
        result = original(*args)
        redis.set(LOCK_KEY, "replacement", ex=60)
        return result

    with patch.object(gc, "_delete_batch", lose_lock), pytest.raises(LockNotOwnedError):
        collect_garbage_task()
    assert redis.get(LOCK_KEY) == b"replacement"
    assert _counts(store, -15) == [1, 1, 2, 1, 0]
    redis.delete(LOCK_KEY)
    collect_garbage_task()
    assert _counts(store, -15) == [0] * 5

    _seed(store, -16, "RETIRED")
    _seed(store, -17, "FAILED")
    _seed(store, -18, "FAILED")
    db.cypher_query("""
        MATCH (p:Project {uid: 1}), (f:File {uid:'f-16/'}), (a:Api {uid:'c-17'})
        CREATE (p)-[:INCLUDES]->(f), (p)-[:HAS_API_CALL]->(a)
    """)
    with pytest.raises(RuntimeError, match="GC failed for 2"):
        collect_garbage_task()
    assert _counts(store, -18) == [0] * 5  # shared ownership blocks only the affected roots
    for uid in [-16, -17]:
        assert _counts(store, uid) == [1, 1, 2, 2, 1]
    db.cypher_query("""
        MATCH (:Project {uid: 1})-[r:INCLUDES|HAS_API_CALL]->(child)
        WHERE child.uid IN ['f-16/', 'c-17'] DELETE r
    """)
    with patch.object(gc, "_BATCH_SIZE", 1):
        collect_garbage_task()
    assert _active_snapshot(store) == snapshot
    assert _counts(store, -16) == _counts(store, -17) == [0] * 5
    print("GC ownership, pagination, Qdrant errors and lock loss passed")


def _changed_candidate(store: QdrantVectorStore) -> None:
    _seed(store, -19, "FAILED")
    count = store.count_points

    def restamp(uid: int) -> int:
        points = count(uid)
        db.cypher_query("MATCH (p:Project {uid: $uid}) SET p.failed_at = p.failed_at - 1", {"uid": uid})
        return points

    with (
        patch.object(QdrantVectorStore, "count_points", side_effect=restamp),
        pytest.raises(RuntimeError, match="GC failed"),
    ):
        collect_garbage_task()
    assert _counts(store, -19) == [1, 1, 2, 2, 1]
    collect_garbage_task()
    assert _counts(store, -19) == [0] * 5


if __name__ == "__main__":
    if os.getenv("ENVIRONMENT") != "fixture":
        raise SystemExit("Use pytest with the isolated GC fixture")
    _schedule()
    if settings.redis.port:
        stores = (settings.redis, settings.neo4j, settings.postgres, settings.qdrant)
        if (
            any(s.host != "127.0.0.1" or not s.port for s in stores)
            or settings.postgres.db != "fixture"
            or settings.qdrant.collection_name != "fixture_gc"
        ):
            raise SystemExit("Refusing to run outside isolated stores")
        ensure_neo4j_schema()
        vector_store = QdrantVectorStore()
        _eligibility(vector_store)
        _retry(vector_store)
        _guards(vector_store)
        _changed_candidate(vector_store)
