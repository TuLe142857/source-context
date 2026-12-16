"""Derive repository status from the current projects and latest indexing jobs."""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import AppException, ErrorCode
from app.enums import IndexingJobStatus, ProjectIndexStatus, RepositoryIndexStatus
from app.indexing.locks import try_mutation_lock
from app.model.indexing_job import IndexingJob
from app.model.project import Project
from app.model.repository import Repository


@dataclass(slots=True)
class RepositoryIndexState:
    """Computed index state of one repository."""

    status: RepositoryIndexStatus
    head_job: IndexingJob | None
    """Job of ``(repo_id, head_commit_sha)``, if any."""
    latest_job: IndexingJob | None
    """Most recently updated job of the repository, for any commit."""


async def get_repository_index_states(db: AsyncSession, repos: Sequence[Repository]) -> dict[int, RepositoryIndexState]:
    """Compute the index state of several repositories with three queries.

    Args:
        db (AsyncSession): Async database session.
        repos (Sequence[Repository]): Repositories to inspect.

    Returns:
        dict[int, RepositoryIndexState]: State keyed by repository ID.
    """
    repo_ids = [repo.id for repo in repos]
    if not repo_ids:
        return {}

    head_jobs = {
        job.repo_id: job
        for job in await db.scalars(
            select(IndexingJob)
            .join(
                Repository,
                and_(
                    IndexingJob.repo_id == Repository.id,
                    IndexingJob.commit_sha == Repository.head_commit_sha,
                ),
            )
            .where(Repository.id.in_(repo_ids))
        )
    }
    latest_jobs = {
        job.repo_id: job
        for job in await db.scalars(
            select(IndexingJob)
            .where(IndexingJob.repo_id.in_(repo_ids))
            .order_by(
                IndexingJob.repo_id,
                IndexingJob.updated_at.desc(),
                IndexingJob.id.desc(),
            )
            .distinct(IndexingJob.repo_id)
        )
    }
    indexed: dict[int, list[str | None]] = {}
    for repo_id, sha in await db.execute(
        select(Project.repo_id, Project.indexed_commit_sha).where(Project.repo_id.in_(repo_ids))
    ):
        indexed.setdefault(repo_id, []).append(sha)

    states: dict[int, RepositoryIndexState] = {}
    for repo in repos:
        repo_id = repo.id
        head_job = head_jobs.get(repo_id)
        latest = latest_jobs.get(repo_id)
        commits = indexed.get(repo_id, [])
        if latest and latest.status == IndexingJobStatus.PROCESSING:
            status = RepositoryIndexStatus.INDEXING
        elif not commits:
            status = RepositoryIndexStatus.UNINDEXED
        elif head_job and head_job.status == IndexingJobStatus.FAILED:
            status = RepositoryIndexStatus.FAILED
        elif all(sha == repo.head_commit_sha for sha in commits):
            status = RepositoryIndexStatus.INDEXED
        elif any(commits):
            status = RepositoryIndexStatus.OUTDATED
        else:
            status = RepositoryIndexStatus.UNINDEXED
        states[repo_id] = RepositoryIndexState(status=status, head_job=head_job, latest_job=latest_jobs.get(repo_id))
    return states


async def get_repository_index_state(db: AsyncSession, repo: Repository) -> RepositoryIndexState:
    """Compute the index state of one repository.

    Args:
        db (AsyncSession): Async database session.
        repo (Repository): Repository to inspect.

    Returns:
        RepositoryIndexState: Computed state.
    """
    return (await get_repository_index_states(db, [repo]))[repo.id]


def get_project_index_status(project: Project, repo: Repository) -> ProjectIndexStatus:
    """Compare a project's indexed commit with its repository head.

    Args:
        project (Project): Project to inspect.
        repo (Repository): The project's repository.

    Returns:
        ProjectIndexStatus: UNINDEXED, INDEXED or OUTDATED.
    """
    if project.indexed_commit_sha is None:
        return ProjectIndexStatus.UNINDEXED
    if project.indexed_commit_sha == repo.head_commit_sha:
        return ProjectIndexStatus.INDEXED
    return ProjectIndexStatus.OUTDATED


async def assert_not_indexing(db: AsyncSession, repo_id: int) -> None:
    """Refuse a change while the repository has a PROCESSING job.

    The pipeline reads the repository's projects while it runs, so projects
    cannot be added, changed or deleted, nor the repository deleted, meanwhile.

    Args:
        db (AsyncSession): Async database session.
        repo_id (int): Repository ID.

    Raises:
        AppException: ``RESOURCE_IN_USE`` if a job is running.
    """
    if await db.scalar(select(Repository.id).where(Repository.id == repo_id).with_for_update()) is None:
        raise AppException(ErrorCode.RESOURCE_NOT_FOUND)
    running = await db.scalar(
        select(IndexingJob.commit_sha).where(
            IndexingJob.repo_id == repo_id,
            IndexingJob.status == IndexingJobStatus.PROCESSING,
        )
    )
    if running is not None:
        raise AppException(
            error_code=ErrorCode.RESOURCE_IN_USE,
            message=(f"Repository {repo_id} is indexing commit {running[:12]}; try again when the job has finished."),
        )
    if not await try_mutation_lock(db, repo_id):
        raise AppException(ErrorCode.RESOURCE_IN_USE, message=f"Repository {repo_id} has an active writer.")
