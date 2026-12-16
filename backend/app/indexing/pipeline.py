"""Coordinate indexing jobs, progress updates and follow-up indexing."""

import asyncio
import logging
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.engine.parser.uast import UASTNode
from app.enums import IndexingJobStatus
from app.indexing import stages
from app.model.indexing_job import IndexingJob
from app.model.project import Project
from app.model.repository import Repository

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


async def execute_repository_indexing_pipeline(job_id: int, db: AsyncSession) -> None:
    """Executes the complete indexing pipeline of one IndexingJob.

    Indexes every project of the job's repository at ``job.commit_sha``. The job
    is SUCCESS or FAILED at the end; on SUCCESS each project's
    ``indexed_commit_sha`` is set to the job's commit.

    Args:
        job_id (int): IndexingJob ID.
        db (AsyncSession): Database session.
    """
    job = await db.get(IndexingJob, job_id)
    if job is None:
        logger.error("IndexingJob %d not found.", job_id)
        return
    repo = await db.get(Repository, job.repo_id)
    if repo is None:
        logger.error("Repository %d of IndexingJob %d not found.", job.repo_id, job_id)
        return
    repo_id = repo.id
    job_commit_sha = job.commit_sha

    try:
        # Step 1: Download/Clone Branch Source
        job.progress_pct = 20
        await db.commit()

        from app.engine.graph.init_db import ensure_neo4j_schema

        await asyncio.to_thread(ensure_neo4j_schema)

        destination, commit_sha = await stages.download_repository_source_stage(
            repo=repo, commit_sha=job.commit_sha, db=db
        )

        projects = list(await db.scalars(select(Project).where(Project.repo_id == repo.id)))

        if projects:
            # Step 2: Tree-sitter AST Parsing
            job.progress_pct = 40
            await db.commit()
            uast_parse_results: dict[int, list[UASTNode]] = {}
            for p in projects:
                uast_parse_results[p.id] = await stages.parse_tree_sitter_ast_stage(
                    project_id=p.id, root_dir=p.path, local_path=destination
                )

            # Step 3: SCIP Indexing & Code Graph Building (Single Combined Stage)
            job.progress_pct = 70
            await db.commit()
            for p in projects:
                await stages.run_scip_and_build_graph_stage(
                    p.id,
                    p.path,
                    str(p.language),
                    destination,
                    uast_parse_results.get(p.id),
                )

            # Step 3b: API links across every project of the workspace, other repositories included
            workspace_project_ids = list(
                await db.scalars(
                    select(Project.id)
                    .join(Repository, Project.repo_id == Repository.id)
                    .where(Repository.workspace_id == repo.workspace_id)
                )
            )
            stages.link_workspace_api_map_stage(workspace_project_ids)

            # Step 4: Vector DB Embeddings Construction
            job.progress_pct = 90
            await db.commit()
            for p in projects:
                await stages.build_vector_embeddings_stage(
                    project_id=p.id,
                    file_roots=uast_parse_results.get(p.id, []),
                    local_path=destination,
                    root_dir=p.path,
                    repo_id=repo.id,
                    workspace_id=repo.workspace_id,
                )

            for p in projects:
                p.indexed_commit_sha = job.commit_sha
        else:
            logger.info("IndexingJob %d: repository %d has no project.", job_id, repo.id)

        job.status = IndexingJobStatus.SUCCESS
        job.progress_pct = 100
        job.error_message = None
        await db.commit()
        logger.info(
            "IndexingJob %d for repo_id=%d (commit %s) completed successfully.",
            job_id,
            repo.id,
            job.commit_sha,
        )

    except Exception as exc:
        logger.exception("IndexingJob %d failed: %s", job_id, exc)
        await db.rollback()
        failed_job = await db.get(IndexingJob, job_id)
        if failed_job is None:
            return
        failed_job.status = IndexingJobStatus.FAILED
        failed_job.error_message = sanitize_error_message(str(exc))
        await db.commit()

    await _index_new_head_if_needed(repo_id, job_commit_sha, db)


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
