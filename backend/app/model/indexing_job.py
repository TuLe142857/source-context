"""SQLAlchemy ORM model for IndexingJob entity."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy import (
    Enum as SQLEnum,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.enums import IndexingJobStatus

from .base import Base

if TYPE_CHECKING:
    from app.model.repository import Repository


class IndexingJob(Base):
    """Indexing of one commit of a repository branch.

    At most one job exists per ``(repo_id, commit_sha)``: re-indexing the same
    commit reuses the row. At most one job per repository is ``PROCESSING`` at a
    time, so two jobs never write the same projects' graph concurrently.
    """

    __tablename__ = "indexing_jobs"
    __table_args__ = (
        UniqueConstraint("repo_id", "commit_sha", name="uq_indexing_jobs_repo_commit"),
        Index(
            "uq_indexing_jobs_one_processing_per_repo",
            "repo_id",
            unique=True,
            postgresql_where=text("status = 'PROCESSING'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    repo_id: Mapped[int] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[IndexingJobStatus] = mapped_column(
        SQLEnum(
            IndexingJobStatus,
            name="indexing_job_status_enum",
            native_enum=False,
        ),
        nullable=False,
        default=IndexingJobStatus.PROCESSING,
        index=True,
    )
    progress_pct: Mapped[int] = mapped_column(default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(
        String(2048), nullable=True, default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    repository: Mapped["Repository"] = relationship(
        "Repository", back_populates="indexing_jobs"
    )
