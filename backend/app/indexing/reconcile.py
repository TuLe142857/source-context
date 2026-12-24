"""Inspect a publish_plan JSONL file. Only an already swapped graph can finish SQL."""

import argparse
import asyncio
import json
from collections import Counter
from dataclasses import replace
from itertools import batched
from pathlib import Path

from neomodel import db as graph_db
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.indexing.locks import repository_writer, verify_writer
from app.indexing.pipeline import _index_new_head_if_needed, finish_sql
from app.indexing.publish import Graph, read_graph
from app.indexing.validation import verify_points
from app.infra.postgres import database
from app.infra.qdrant import QdrantVectorStore
from app.model import Project, Repository


class Record(BaseModel):
    """One project line emitted before the first Qdrant update."""

    workspace: int
    repo: int
    job: int
    task: str
    barrier: str
    project: int
    incoming: Graph
    previous: Graph | None
    retired: int | None


def inspect_points(store: QdrantVectorStore, record: Record) -> dict[int, dict[str, object]]:
    """Group payloads by actual graph owner, even during a partial relabel."""
    result: dict[int, dict[str, object]] = {}
    for uid in (record.project, record.incoming.uid, record.retired):
        if uid is None:
            continue
        owners: Counter[str] = Counter()
        for batch in batched(store.point_nodes(uid, record.workspace, record.repo), 512):
            rows, _ = graph_db.cypher_query(
                """
                UNWIND $ids AS id
                OPTIONAL MATCH (n:Node {uid: id})
                OPTIONAL MATCH (p:Project)-[:INCLUDES]->(f:File) WHERE f.uid = n.file_node_uid
                RETURN p.uid, count(*)
            """,
                {"ids": [node for node, _ in batch]},
            )
            for owner, count in rows:
                owners[str(owner)] += count
        roots, _ = graph_db.cypher_query(
            """
            MATCH (p:Project {uid: $uid}) RETURN p.status, p.indexing_job_id, p.commit_hash, elementId(p)
        """,
            {"uid": uid},
        )
        result[uid] = {"root": roots, "points": store.count_points(uid), "owners": dict(owners)}
    return result


def _verify_swap(store: QdrantVectorStore, record: Record) -> None:
    incoming = record.incoming
    if (
        record.project <= 0
        or incoming.uid >= 0
        or incoming.job != record.job
        or read_graph(record.project, "ACTIVE") != replace(incoming, uid=record.project)
        or store.has_root(incoming.uid)
        or read_graph(incoming.uid, "PUBLISHING") is not None
    ):
        raise RuntimeError("Incoming graph has not completed the expected swap")
    verify_points(store, record.workspace, record.repo, record.project, record.job, incoming.points)
    old, retired = record.previous, record.retired
    if old:
        if (
            retired is None
            or retired >= 0
            or old.uid != record.project
            or read_graph(retired, "RETIRED") != replace(old, uid=retired)
        ):
            raise RuntimeError("Previous graph has not retired as expected")
        verify_points(store, record.workspace, record.repo, retired, old.job, old.points)
    elif retired is not None:
        raise ValueError("Unexpected retirement UID")


async def complete_sql(session: AsyncSession, store: QdrantVectorStore, records: list[Record]) -> None:
    """Finish a confirmed swap under the writer lock without replaying any payload move."""
    first = records[0]
    async with repository_writer(session, first.repo) as lock:
        if lock is None:
            raise RuntimeError("Repository writer still active")
        repo = await session.get(Repository, first.repo, populate_existing=True)
        ids = set(await session.scalars(select(Project.id).where(Project.repo_id == first.repo)))
        if (
            repo is None
            or first.workspace != repo.workspace_id
            or len(ids) != len(records)
            or ids != {r.project for r in records}
        ):
            raise ValueError("Expected exactly one record per current project")
        await session.commit()
        for r in records:
            if (r.workspace, r.repo, r.job, r.task, r.barrier, r.incoming.sha) != (
                first.workspace,
                first.repo,
                first.job,
                first.task,
                first.barrier,
                first.incoming.sha,
            ):
                raise ValueError("Mixed publication records")
            _verify_swap(store, r)
        await verify_writer(lock, first.repo)
        await finish_sql(session, first.repo, first.job, first.incoming.sha, first.barrier)
    await _index_new_head_if_needed(first.repo, first.incoming.sha, session)


async def _run(path: Path, finish: bool) -> None:
    records = [Record.model_validate_json(line) for line in path.read_text().splitlines() if line.strip()]
    if not records:
        raise ValueError("Missing publish_plan records")
    store = QdrantVectorStore()
    for record in records:
        print(json.dumps(inspect_points(store, record)))
    if finish:
        async with database.async_session_factory() as session:
            await complete_sql(session, store, records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path)
    parser.add_argument("--finish-sql", action="store_true")
    args = parser.parse_args()
    asyncio.run(_run(args.records, args.finish_sql))
