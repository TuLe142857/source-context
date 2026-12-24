"""Indexing jobs: triggering, listing and the shared enqueue rule."""

from collections.abc import Sequence

from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import AppException, ErrorCode
from app.enums import IndexingJobStatus, RepositoryIndexStatus
from app.indexing.locks import try_mutation_lock
from app.model.indexing_job import IndexingJob
from app.model.project import Project
from app.model.repository import Repository
from app.model.user import User
from app.schemas.indexing import (
    IndexingJobResponse,
    SkippedRepository,
    WorkspaceIndexingResult,
)
from app.services.access_control import (
    assert_repository_access,
    assert_workspace_access,
    get_accessible_workspace_ids,
)
from app.services.index_status import get_repository_index_states
from app.tasks import index_repository_task


class IndexingRejectedError(AppException):
    """Raised when an indexing job cannot be started; ``reason`` is machine readable."""

    def __init__(self, reason: str, error_code: ErrorCode, message: str) -> None:
        super().__init__(error_code=error_code, message=message)
        self.reason = reason


async def enqueue_repository_index(db: AsyncSession, repo: Repository, *, force: bool = False) -> IndexingJob:
    """Start indexing the head commit of a repository, without any access check.

    Shared by the REST API, the GitHub push webhook and the indexing task itself
    (auto-index of a head that moved during a job). The job for
    ``(repo_id, head_commit_sha)`` is reused when it exists, so retrying a failed
    commit or re-indexing it never creates a second row.

    The session is committed: commit or flush the caller's own changes before
    calling, since a conflict rolls the session back.

    Args:
        db (AsyncSession): Async database session.
        repo (Repository): Repository to index.
        force (bool, optional): Re-index even if every project is already indexed
            at the head commit. Defaults to False.

    Returns:
        IndexingJob: The PROCESSING job handed to the worker.

    Raises:
        IndexingRejectedError: ``PROCESSING`` if the repository already has a running
            job, ``NO_PROJECTS`` if it has no project, ``UP_TO_DATE`` if the head is
            already indexed and ``force`` is False.
    """
    repo_id = repo.id
    current = await db.get(Repository, repo_id, populate_existing=True, with_for_update=True)
    if current is None:
        raise IndexingRejectedError("NOT_FOUND", ErrorCode.RESOURCE_NOT_FOUND, "Repository no longer exists.")
    repo = current
    running = await db.scalar(
        select(IndexingJob).where(
            IndexingJob.repo_id == repo.id,
            IndexingJob.status == IndexingJobStatus.PROCESSING,
        )
    )
    if running is not None:
        raise _already_running(repo, running.commit_sha)
    # Never briefly take a queued worker's key just to reject a second enqueue.
    if not await try_mutation_lock(db, repo_id):
        raise _already_running(repo, repo.head_commit_sha)

    projects = list(
        await db.scalars(select(Project).where(Project.repo_id == repo.id).execution_options(populate_existing=True))
    )
    if not projects:
        raise IndexingRejectedError(
            "NO_PROJECTS",
            ErrorCode.BAD_REQUEST,
            f"Repository {repo.id} has no project configured to index.",
        )

    head_sha = repo.head_commit_sha
    job = await db.scalar(
        select(IndexingJob)
        .where(IndexingJob.repo_id == repo.id, IndexingJob.commit_sha == head_sha)
        .execution_options(populate_existing=True)
    )
    if job is None:
        job = IndexingJob(
            repo_id=repo.id,
            commit_sha=head_sha,
            status=IndexingJobStatus.PROCESSING,
            progress_pct=0,
        )
        db.add(job)
    else:
        up_to_date = all(p.indexed_commit_sha == head_sha for p in projects)
        if job.status == IndexingJobStatus.SUCCESS and up_to_date and not force:
            raise IndexingRejectedError(
                "UP_TO_DATE",
                ErrorCode.ACTION_ALREADY_PERFORMED,
                f"Commit {head_sha[:12]} of repository {repo.id} is already indexed.",
            )
        job.status = IndexingJobStatus.PROCESSING
        job.progress_pct = 0
        job.error_message = None

    try:
        await db.commit()
    except IntegrityError:
        # Another request started a job for this repository in the meantime.
        await db.rollback()
        raise IndexingRejectedError(
            "PROCESSING", ErrorCode.ACTION_CONFLICT, f"Repository {repo_id} already indexing."
        ) from None

    try:
        index_repository_task.delay(job.id)
    except Exception as exc:
        # The broker may have accepted a message despite a timeout. Only fail
        # this specific enqueue if no worker has claimed it in the meantime.
        await db.execute(
            update(IndexingJob)
            .where(
                IndexingJob.id == job.id,
                IndexingJob.updated_at == job.updated_at,
                IndexingJob.status == IndexingJobStatus.PROCESSING,
                IndexingJob.progress_pct == 0,
            )
            .values(status=IndexingJobStatus.FAILED, error_message="Could not dispatch indexing job.")
        )
        await db.commit()
        raise IndexingRejectedError(
            "DISPATCH_FAILED", ErrorCode.SYSTEM_ERROR, "Could not dispatch indexing job."
        ) from exc
    return job


def _already_running(repo: Repository, commit_sha: str) -> IndexingRejectedError:
    return IndexingRejectedError(
        "PROCESSING",
        ErrorCode.ACTION_CONFLICT,
        f"Repository {repo.id} is already indexing commit {commit_sha[:12]}.",
    )


class IndexingService:
    """Indexing endpoints for an authenticated user."""

    def __init__(self, session: AsyncSession, current_user: User) -> None:
        self.session = session
        self.current_user = current_user

    async def trigger_repository_indexing(self, repo_id: int, force: bool = False) -> IndexingJobResponse:
        """Index the head commit of one repository."""
        repo = await assert_repository_access(self.session, self.current_user, repo_id)
        job = await enqueue_repository_index(self.session, repo, force=force)
        return IndexingJobResponse.model_validate(job)

    async def trigger_workspace_indexing(
        self, workspace_id: int, only_outdated: bool = True
    ) -> WorkspaceIndexingResult:
        """Index the head commit of every repository of a workspace."""
        await assert_workspace_access(self.session, self.current_user, workspace_id)

        repos = list(
            await self.session.scalars(
                select(Repository).where(Repository.workspace_id == workspace_id).order_by(Repository.id)
            )
        )
        states = await get_repository_index_states(self.session, repos)
        wanted = {
            RepositoryIndexStatus.UNINDEXED,
            RepositoryIndexStatus.OUTDATED,
            RepositoryIndexStatus.FAILED,
        }

        result = WorkspaceIndexingResult()
        for repo in repos:
            if only_outdated and states[repo.id].status not in wanted:
                continue
            try:
                job = await enqueue_repository_index(self.session, repo)
            except IndexingRejectedError as exc:
                result.skipped.append(SkippedRepository(repo_id=repo.id, reason=exc.reason))
            else:
                result.created.append(IndexingJobResponse.model_validate(job))
        return result

    async def list_repository_jobs(
        self,
        repo_id: int,
        page: int = 1,
        per_page: int = 20,
        status: IndexingJobStatus | None = None,
    ) -> tuple[list[IndexingJobResponse], int]:
        """List the jobs of one repository, newest first."""
        await assert_repository_access(self.session, self.current_user, repo_id)
        return await self._list_jobs([IndexingJob.repo_id == repo_id], page, per_page, status)

    async def list_workspace_jobs(
        self,
        workspace_id: int,
        page: int = 1,
        per_page: int = 20,
        status: IndexingJobStatus | None = None,
    ) -> tuple[list[IndexingJobResponse], int]:
        """List the jobs of every repository of a workspace, newest first."""
        await assert_workspace_access(self.session, self.current_user, workspace_id)
        repo_ids = select(Repository.id).where(Repository.workspace_id == workspace_id)
        return await self._list_jobs([IndexingJob.repo_id.in_(repo_ids)], page, per_page, status)

    async def get_job(self, job_id: int) -> IndexingJobResponse:
        """Return one job, if the user can access its repository."""
        row = (
            await self.session.execute(
                select(IndexingJob, Repository.workspace_id)
                .join(Repository, IndexingJob.repo_id == Repository.id)
                .where(IndexingJob.id == job_id)
            )
        ).one_or_none()
        accessible = await get_accessible_workspace_ids(self.session, self.current_user)
        if row is None or row[1] not in accessible:
            raise AppException(
                error_code=ErrorCode.RESOURCE_NOT_FOUND,
                message=f"Indexing job {job_id} not found.",
            )
        return IndexingJobResponse.model_validate(row[0])

    async def _list_jobs(
        self,
        conditions: Sequence[ColumnElement[bool]],
        page: int,
        per_page: int,
        status: IndexingJobStatus | None,
    ) -> tuple[list[IndexingJobResponse], int]:
        where = list(conditions)
        if status is not None:
            where.append(IndexingJob.status == status)

        total = await self.session.scalar(select(func.count()).select_from(IndexingJob).where(*where))
        jobs = await self.session.scalars(
            select(IndexingJob)
            .where(*where)
            .order_by(IndexingJob.created_at.desc(), IndexingJob.id.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
        )
        return [IndexingJobResponse.model_validate(j) for j in jobs], total or 0
