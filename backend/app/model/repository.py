"""SQLAlchemy ORM model for Repository entity."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from app.model.indexing_job import IndexingJob
    from app.model.project import Project
    from app.model.repo_profile import RepoProfile
    from app.model.user import User
    from app.model.workspace import Workspace


class Repository(Base):
    """One branch of a GitHub repository tracked by one workspace.

    Workspaces that track the same GitHub repository or branch each get their
    own row: data is duplicated on purpose to keep the model flat.

    The index status of the branch is not stored here: look up the
    ``IndexingJob`` with this ``id`` and ``head_commit_sha``. No job means the
    head commit is not indexed yet.
    """

    __tablename__ = "repositories"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "git_url",
            "branch_name",
            name="uq_repositories_workspace_git_url_branch",
        ),
        # GitHub push webhook looks rows up by (git_url, branch_name) across workspaces
        Index("ix_repositories_git_url_branch_name", "git_url", "branch_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    """Display name, e.g. ``owner/repo``."""

    git_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    """Normalized GitHub URL, used to clone and to match webhook events."""

    branch_name: Mapped[str] = mapped_column(String(255), nullable=False)
    head_commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    """Latest commit of the branch on GitHub."""

    added_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, default=None
    )
    auto_index: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    """Index automatically when GitHub sends a push event for this branch."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    workspace: Mapped["Workspace"] = relationship(
        "Workspace", back_populates="repositories"
    )
    added_by_user: Mapped["User | None"] = relationship(
        "User", back_populates="added_repositories"
    )
    projects: Mapped[list["Project"]] = relationship(
        "Project", back_populates="repository", cascade="all, delete-orphan"
    )
    indexing_jobs: Mapped[list["IndexingJob"]] = relationship(
        "IndexingJob", back_populates="repository", cascade="all, delete-orphan"
    )
    profile: Mapped["RepoProfile | None"] = relationship(
        "RepoProfile",
        back_populates="repository",
        uselist=False,
        cascade="all, delete-orphan",
    )
