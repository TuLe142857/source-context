"""Exercise interruption boundaries with disposable PostgreSQL, Neo4j and vector stores."""

from pathlib import Path
from time import perf_counter
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

import pytest
from neomodel import db
from qdrant_client.models import PointStruct
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import AppException
from app.domain.source_file import SourceLanguage
from app.enums import IndexingJobStatus, RepositoryIndexStatus
from app.indexing import pipeline, publish, stages
from app.indexing.locks import repository_writer
from app.indexing.reconcile import Record, complete_sql, inspect_points
from app.infra.postgres import database
from app.infra.qdrant import QdrantVectorStore
from app.model import IndexingJob, Project, Repository, User, Workspace
from app.schemas.project import ProjectCreateRequest, ProjectUpdateRequest
from app.services import indexing_service
from app.services.index_status import get_repository_index_state
from app.services.project_service import ProjectService
from app.services.repository_service import RepositoryService
from app.services.workspace_service import WorkspaceService


async def _seed(session: AsyncSession, owner: User, sha: str, number: int) -> tuple[Repository, IndexingJob, list[int]]:
    workspace = Workspace(owner_id=owner.id, workspace_name=f"case-{number}")
    repo = Repository(
        workspace=workspace,
        name="tiny",
        git_url="https://github.com/test/tiny",
        branch_name="main",
        head_commit_sha=sha,
    )
    ids = [100 + number * 2, 101 + number * 2]
    session.add_all(
        [Project(id=uid, repository=repo, path=f"part{i}", language=SourceLanguage.PYTHON) for i, uid in enumerate(ids)]
    )
    job = IndexingJob(repository=repo, commit_sha=sha)
    session.add(job)
    await session.commit()
    return repo, job, ids


async def _interrupt(session: AsyncSession, job: IndexingJob, store: QdrantVectorStore, case: str) -> None:
    job.status = IndexingJobStatus.PROCESSING
    job.progress_pct = 0
    await session.commit()
    move = publish.Publication.move
    swap = publish.Publication.swap
    transition = publish._transition
    original_begin = publish.Publication.begin

    def begin(plan: publish.Publication, barrier: str) -> None:
        original_begin(plan, barrier)
        if case == "frozen":
            raise RuntimeError("fixture interrupted after PUBLISHING")

    def move_side(plan: publish.Publication, *, old: bool) -> None:
        move(plan, old=old)
        if case == ("old" if old else "new"):
            raise RuntimeError("fixture interrupted after payload move")

    def swap_all(plan: publish.Publication) -> None:
        if case == "mismatch":
            last = plan.changes[-1].incoming
            assert last
            db.cypher_query("MATCH (p:Project {uid: $uid}) SET p.status='BUILDING'", {"uid": last.uid})
        swap(plan)

    with (
        patch.object(publish.Publication, "begin", begin),
        patch.object(publish.Publication, "move", move_side),
        patch.object(publish.Publication, "swap", swap_all),
        patch.object(publish, "_transition", wraps=transition) as transitions,
        patch.object(pipeline, "finish_sql", side_effect=RuntimeError("fixture before SQL")),
        patch.object(publish.logger, "info", wraps=publish.logger.info) as events,
    ):
        await pipeline.execute_repository_indexing_pipeline(job.id, session, task_id=case)
    records = [Record.model_validate_json(c.args[1]) for c in events.call_args_list if c.args[0] == "publish_plan %s"]
    assert len(records) == 2
    await session.refresh(job)
    assert job.status == IndexingJobStatus.PROCESSING and job.progress_pct == 95
    await session.commit()
    with patch.object(store, "move_points") as relabel:
        await pipeline.execute_repository_indexing_pipeline(job.id, session, task_id="redelivered")
        relabel.assert_not_called()
    if case == "mismatch":
        assert transitions.call_count == 6  # both freezes and four attempted swaps
    for record in records:
        assert record.previous and record.retired
        active = publish.read_graph(record.project, "ACTIVE")
        assert active
        assert active.element == (record.incoming.element if case == "sql" else record.previous.element)
        report = inspect_points(store, record)
        assert report[record.retired]["points"] == (0 if case == "frozen" else 1)
        assert report[record.project]["points"] == (0 if case == "old" else 1)
        assert report[record.incoming.uid]["points"] == (1 if case in ("frozen", "old") else 0)
        if case in ("new", "mismatch"):
            assert report[record.project]["owners"] == {str(record.incoming.uid): 1}
    if case == "sql":
        with pytest.raises(ValueError):
            await complete_sql(session, store, records[:1])
        await complete_sql(session, store, records)
        await session.refresh(job)
        assert job.status == IndexingJobStatus.SUCCESS
    else:
        with pytest.raises(RuntimeError):
            await complete_sql(session, store, records)
    await session.commit()


async def _mutations(
    session: AsyncSession, owner: User, repo: Repository, ids: list[int], store: QdrantVectorStore
) -> None:
    service = ProjectService(session, owner)
    workspace_id = repo.workspace_id
    assert (await get_repository_index_state(session, repo)).status == RepositoryIndexStatus.INDEXED
    project = await service.create_project(repo.id, ProjectCreateRequest(path="extra", language=SourceLanguage.PYTHON))
    assert (await get_repository_index_state(session, repo)).status == RepositoryIndexStatus.OUTDATED
    await service.delete_project(project.id)
    assert (await get_repository_index_state(session, repo)).status == RepositoryIndexStatus.INDEXED
    with patch.object(indexing_service.index_repository_task, "delay", side_effect=OSError("broker offline")):
        with pytest.raises(indexing_service.IndexingRejectedError) as error:
            await indexing_service.enqueue_repository_index(session, repo, force=True)
        assert error.value.reason == "DISPATCH_FAILED"
        assert (await get_repository_index_state(session, repo)).status == RepositoryIndexStatus.FAILED
    before = [publish.read_graph(uid, "ACTIVE") for uid in ids]
    await service.update_project(ids[0], ProjectUpdateRequest(path="moved"))
    assert publish.read_graph(ids[0], "ACTIVE") is None and not store.has_root(ids[0])
    assert publish.read_graph(ids[1], "ACTIVE") == before[1]
    await service.delete_project(ids[1])
    assert publish.read_graph(ids[1], "ACTIVE") is None and not store.has_root(ids[1])
    for graph in before:
        assert graph
        rows, _ = db.cypher_query(
            """
            MATCH (p:Project {status:'RETIRED'}) WHERE elementId(p)=$element
            AND p.retired_at IS NOT NULL AND p.published_at IS NOT NULL RETURN p.uid
        """,
            {"element": graph.element},
        )
        assert rows[0][0] < 0 and store.count_points(rows[0][0], workspace_id, repo.id) == 1


async def _revalidate(session: AsyncSession, repo: Repository, ids: list[int], case: str) -> None:
    before = [publish.read_graph(uid, "ACTIVE") for uid in ids]
    with patch.object(indexing_service.index_repository_task, "delay") as dispatch:
        job = await indexing_service.enqueue_repository_index(session, repo, force=True)
        dispatch.assert_called_once_with(job.id)
    embed = stages.build_vector_embeddings_stage

    async def edited(*args: Any, **kwargs: Any) -> dict[str, Any]:
        assert not session.in_transaction()
        result = await embed(*args, **kwargs)
        if case == "config":
            async with database.async_session_factory() as other:
                await other.execute(update(Project).where(Project.id == ids[0]).values(path="changed"))
                await other.commit()
        return result

    with (
        patch.object(stages, "build_vector_embeddings_stage", edited),
        patch.object(
            pipeline.RepositoryManager,
            "checkout_sha",
            return_value="different" if case == "sha" else repo.head_commit_sha,
        ),
    ):
        await pipeline.execute_repository_indexing_pipeline(job.id, session)
    await session.refresh(job)
    assert job.status == IndexingJobStatus.FAILED
    assert ("configuration changed" if case == "config" else "Checkout changed") in str(job.error_message)
    assert [publish.read_graph(uid, "ACTIVE") for uid in ids] == before


def measure_moves(store: QdrantVectorStore, count: int) -> None:
    """Time both relabels on two synthetic point groups without graph build time."""
    synthetic = QdrantVectorStore(client=store.client, collection_name="fixture_moves")
    synthetic.ensure_collection(2)
    for group, uid in enumerate((1, -1)):
        for start in range(0, count, 512):
            synthetic.client.upsert(
                synthetic.collection_name,
                points=[
                    PointStruct(
                        id=group * count + i,
                        vector=[1.0, 0.0],
                        payload={"workspace_id": 1, "repo_id": 1, "project_id": uid, "indexing_job_id": 101},
                    )
                    for i in range(start, min(count, start + 512))
                ],
                wait=True,
            )
    for source, target in ((1, -2), (-1, 1)):
        started = perf_counter()
        synthetic.move_points(1, 1, source, target, count)
        print("synthetic", count, source, target, round(perf_counter() - started, 6), "s")


async def check_publication(root: Path, store: QdrantVectorStore, owner: User, sha: str, index: Mock) -> None:
    """Test full publish, rollback, SQL recovery, duplicate delivery and lifecycle operations."""
    for i in range(2):
        folder = root / f"part{i}"
        folder.mkdir()
        (folder / "tiny.py").write_text("def tiny():\n    return 1\n")
    stages.download_repository_source_stage = AsyncMock(return_value=(root, sha))
    index.side_effect = None
    index.return_value = b""
    for number, case in enumerate(
        ["frozen", "old", "new", "mismatch", "sql", "mutate", "repo", "workspace", "sha", "config", "empty"]
    ):
        async with database.async_session_factory() as session:
            repo, job, ids = await _seed(session, owner, sha, number)
            if case == "frozen":
                async with repository_writer(session, repo.id) as lock:
                    assert lock
                    await pipeline.execute_repository_indexing_pipeline(job.id, session)
                    assert job.progress_pct == 0
                    with pytest.raises(AppException):
                        await WorkspaceService(session, owner).delete_workspace(repo.workspace_id)
                    await session.rollback()
                    await session.refresh(job)
                    await session.refresh(repo)
            await pipeline.execute_repository_indexing_pipeline(job.id, session)
            await session.refresh(job)
            assert job.status == IndexingJobStatus.SUCCESS, job.error_message
            if case == "mutate":
                await _mutations(session, owner, repo, ids, store)
            elif case in ("repo", "workspace"):
                if case == "repo":
                    await RepositoryService(session, owner).delete_repository(repo.id)
                else:
                    await WorkspaceService(session, owner).delete_workspace(repo.workspace_id)
                for uid in ids:
                    assert not store.has_root(uid) and publish.read_graph(uid, "ACTIVE") is None
            elif case in ("config", "sha"):
                await _revalidate(session, repo, ids, case)
            elif case == "empty":
                (root / "part0/tiny.py").write_text("")
                job.status = IndexingJobStatus.PROCESSING
                job.progress_pct = 0
                await session.commit()
                await pipeline.execute_repository_indexing_pipeline(job.id, session)
                await session.refresh(job)
                assert job.status == IndexingJobStatus.SUCCESS and not store.has_root(ids[0])
                assert store.count_points(ids[1]) == 1
            else:
                await _interrupt(session, job, store, case)
            print("publish check", case, "passed")
