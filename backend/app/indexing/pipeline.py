"""Coordinate indexing jobs, progress updates and follow-up indexing."""

import asyncio
import hashlib
import logging
import re
from datetime import UTC
from time import perf_counter

from neo4j.exceptions import DriverError, Neo4jError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.engine.graph.files import iter_build_files
from app.engine.graph.init_db import ensure_neo4j_schema
from app.engine.graph.model import ProjectNodeModel
from app.enums import IndexingJobStatus
from app.indexing import stages
from app.indexing.locks import repository_writer, verify_writer
from app.indexing.publish import Publication
from app.indexing.validation import validate_build
from app.infra.qdrant import QdrantVectorStore
from app.model.indexing_job import IndexingJob
from app.model.project import Project
from app.model.repository import Repository
from app.repository_manager import RepositoryManager

logger = logging.getLogger(__name__)


def sanitize_error_message(msg: str) -> str:
    """Sanitizes error messages to prevent leaking credentials or internal IDs.

    Args:
        msg (str): Raw error string.

    Returns:
        str: Sanitized error string safe for client display.
    """
    cleaned = re.sub(r"(ghs_[a-zA-Z0-9_]+|Bearer\s+[a-zA-Z0-9_\-\.]+)", "***", msg)
    cleaned = re.sub(r"://[^@\s]+@", "://***@", cleaned)
    cleaned = re.sub(r"/installations/\d+", "/installations/***", cleaned)
    return cleaned


# A committed barrier before the first cross-store write. Redelivery must not
# interpret a partially moved positive vector group as the old index.
PUBLISH_PROGRESS = 95


async def _projects(db: AsyncSession, repo_id: int) -> list[Project]:
    return list(
        await db.scalars(
            select(Project)
            .where(Project.repo_id == repo_id)
            .order_by(Project.id)
            .execution_options(populate_existing=True)
        )
    )


def _config(repo: Repository, projects: list[Project]) -> str:
    fields = (repo.workspace_id, repo.git_url, repo.branch_name, [(p.id, p.path, str(p.language)) for p in projects])
    return hashlib.sha256(repr(fields).encode()).hexdigest()


def _barrier(job: IndexingJob, config: str) -> str:
    return f"{job.updated_at.astimezone(UTC).isoformat()}/{config}"


async def _running_job(db: AsyncSession, job_id: int, repo_id: int, sha: str) -> IndexingJob:
    job = await db.get(IndexingJob, job_id, populate_existing=True, with_for_update=True)
    if job is None or job.repo_id != repo_id or job.commit_sha != sha or job.status != IndexingJobStatus.PROCESSING:
        raise RuntimeError(f"Indexing job {job_id} no longer owns repository {repo_id}")
    return job


async def finish_sql(db: AsyncSession, repo_id: int, job_id: int, sha: str, barrier: str) -> None:
    """Commit all project SHAs and SUCCESS only for the same validated publication."""
    job = await _running_job(db, job_id, repo_id, sha)
    repo = await db.get(Repository, repo_id, populate_existing=True)
    projects = await _projects(db, repo_id)
    if (
        repo is None
        or not projects
        or job.progress_pct != PUBLISH_PROGRESS
        or _barrier(job, _config(repo, projects)) != barrier
    ):
        raise RuntimeError("Repository or job changed during publication")
    for project in projects:
        project.indexed_commit_sha = sha
    job.status = IndexingJobStatus.SUCCESS
    job.progress_pct = 100
    job.error_message = None
    await db.commit()


async def execute_repository_indexing_pipeline(job_id: int, db: AsyncSession, *, task_id: str = "local") -> None:
    """Run only a queued invocation, holding the repository lock through SQL completion."""
    repo_id = await db.scalar(select(IndexingJob.repo_id).where(IndexingJob.id == job_id))
    await db.commit()
    if repo_id is None:
        return
    async with repository_writer(db, repo_id) as lock:
        if lock is None:
            logger.info("Writer busy repo=%s job=%s task=%s", repo_id, job_id, task_id)
            return
        job = await db.get(IndexingJob, job_id, populate_existing=True, with_for_update=True)
        if job is None or job.repo_id != repo_id or job.status != IndexingJobStatus.PROCESSING or job.progress_pct:
            logger.warning(
                "Skipped stale or interrupted delivery repo=%s job=%s task=%s progress=%s",
                repo_id,
                job_id,
                task_id,
                job.progress_pct if job else None,
            )
            await db.rollback()
            return
        sha = job.commit_sha
        completed = await _run(db, lock, job, task_id)
    if completed:
        await _index_new_head_if_needed(repo_id, sha, db)


async def _run(db: AsyncSession, lock: AsyncConnection, job: IndexingJob, task_id: str) -> bool:
    repo_id, job_id, sha = job.repo_id, job.id, job.commit_sha
    roots: dict[int, ProjectNodeModel] = {}
    publishing = False
    try:
        repo = await db.get(Repository, repo_id, populate_existing=True)
        projects = await _projects(db, repo_id)
        if repo is None or not projects:
            raise ValueError("No repository projects to index")
        config = _config(repo, projects)
        job.progress_pct = 20
        await db.commit()
        await asyncio.to_thread(ensure_neo4j_schema)
        destination, commit_sha = await stages.download_repository_source_stage(repo=repo, commit_sha=sha, db=db)
        if commit_sha != sha:
            raise ValueError("Checkout SHA does not match the indexing job")

        await verify_writer(lock, repo_id)
        job.progress_pct = 40
        await db.commit()
        plan = Publication(repo.workspace_id, repo_id, job_id, task_id, QdrantVectorStore())
        for p in projects:
            roots[p.id] = stages.start_build(job_id, sha, p.path, store=plan.store)
            logger.info(
                "Build repo=%d project=%d job=%d task=%s root=%d sha=%s",
                repo_id,
                p.id,
                job_id,
                task_id,
                roots[p.id].uid,
                sha,
            )

        for index, p in enumerate(projects):
            root = roots[p.id]
            parsed = await stages.parse_tree_sitter_ast_stage(
                root_uid=root.uid, root_dir=p.path, local_path=destination
            )
            files = {f.path: f for f in iter_build_files(root.uid)}
            if parsed != files:
                raise RuntimeError(f"Stored file inventory mismatch on graph {root.uid}")
            del parsed
            result = await stages.run_scip_and_build_graph_stage(
                p.id, p.path, str(p.language), destination, files=files, root_uid=root.uid
            )
            vectors = await stages.build_vector_embeddings_stage(
                root=root, store=plan.store, repo_id=repo_id, workspace_id=repo.workspace_id
            )
            validate_build(root.uid, files, result["references"], result["api_map"], vectors["qdrant_points"])
            del files
            plan.prepare(p.id, root)
            await verify_writer(lock, repo_id)
            job = await _running_job(db, job_id, repo_id, sha)
            job.progress_pct = 40 + 50 * (index + 1) // len(projects)
            await db.commit()

        if await asyncio.to_thread(RepositoryManager().checkout_sha, destination) != sha:
            raise ValueError("Checkout changed during indexing")
        await verify_writer(lock, repo_id)
        job = await _running_job(db, job_id, repo_id, sha)
        repo = await db.get(Repository, repo_id, populate_existing=True)
        if repo is None or _config(repo, await _projects(db, repo_id)) != config:
            raise RuntimeError("Repository configuration changed during indexing")
        job.progress_pct = PUBLISH_PROGRESS
        await db.commit()
        publishing = True
        barrier = _barrier(job, config)
        logger.info("Starting publish repo=%d job=%d task=%s barrier=%s", repo_id, job_id, task_id, barrier)
        plan.begin(barrier)
        await verify_writer(lock, repo_id)
        start = perf_counter()
        plan.move(old=True)
        await verify_writer(lock, repo_id)
        plan.move(old=False)
        await verify_writer(lock, repo_id)
        plan.swap()
        logger.info(
            "Publication window repo=%d job=%d task=%s seconds=%.6f", repo_id, job_id, task_id, perf_counter() - start
        )
        await verify_writer(lock, repo_id)
        await finish_sql(db, repo_id, job_id, sha, barrier)
        logger.info("Indexing complete repo=%d job=%d task=%s sha=%s", repo_id, job_id, task_id, sha)
    except Exception as exc:
        await db.rollback()
        if publishing:
            logger.exception(
                "Reconciliation required repo=%d job=%d task=%s roots=%s",
                repo_id,
                job_id,
                task_id,
                {p: r.uid for p, r in roots.items()},
            )
            return False
        logger.exception("Build failed repo=%d job=%d task=%s", repo_id, job_id, task_id)
        try:
            stages.fail_builds(roots)
        except (Neo4jError, DriverError, OSError):
            logger.exception("Failed to mark unfinished graphs of job %d", job_id)
        await verify_writer(lock, repo_id)
        failed = await db.get(IndexingJob, job_id, populate_existing=True, with_for_update=True)
        if (
            failed is None
            or failed.status != IndexingJobStatus.PROCESSING
            or failed.repo_id != repo_id
            or failed.commit_sha != sha
            or failed.progress_pct >= PUBLISH_PROGRESS
        ):
            await db.rollback()
            return False
        failed.status = IndexingJobStatus.FAILED
        failed.error_message = sanitize_error_message(str(exc))[:2048]
        await db.commit()
    return True


async def _index_new_head_if_needed(repo_id: int, indexed_commit_sha: str, db: AsyncSession) -> None:
    """Start a job for the repository head if it moved while the last job ran.

    Only for repositories with ``auto_index``: GitHub push events that arrive
    during a job update ``head_commit_sha`` but cannot start a second job. A
    failed job is never retried here, since the head did not move.

    Args:
        repo_id (int): Repository ID.
        indexed_commit_sha (str): Commit of the job that just ended.
        db (AsyncSession): Database session.
    """
    from app.services.indexing_service import (
        IndexingRejectedError,
        enqueue_repository_index,
    )

    repo = await db.get(Repository, repo_id, populate_existing=True)
    if repo is None or not repo.auto_index or repo.head_commit_sha == indexed_commit_sha:
        return
    try:
        job = await enqueue_repository_index(db, repo)
    except IndexingRejectedError as exc:
        logger.info("No follow-up indexing for repo_id=%d: %s", repo_id, exc.reason)
    else:
        logger.info(
            "Head of repo_id=%d moved; started IndexingJob %d for commit %s.",
            repo_id,
            job.id,
            job.commit_sha,
        )
