"""SQLAlchemy ORM model for Project entity."""

from typing import TYPE_CHECKING

from sqlalchemy import Enum as SQLEnum, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base
from app.domain.source_file import SourceLanguage

if TYPE_CHECKING:
    from app.model.repository import Repository
    from app.model.subrepo_profile import SubrepoProfile


class Project(Base):
    """A project root directory and its language inside a repository branch."""

    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint(
            "repo_id", "path", "language", name="uq_projects_repo_path_language"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    repo_id: Mapped[int] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    language: Mapped[SourceLanguage] = mapped_column(
        SQLEnum(SourceLanguage, name="language_enum", native_enum=False),
        nullable=False,
    )
    path: Mapped[str] = mapped_column(String(1024), nullable=False)
    """Project root, relative to the repository root."""

    indexed_commit_sha: Mapped[str | None] = mapped_column(
        String(40), nullable=True, default=None
    )
    """Commit the project's graph and vectors currently reflect; ``None`` if never indexed."""

    # Relationships
    repository: Mapped["Repository"] = relationship(
        "Repository", back_populates="projects"
    )
    subrepo_profile: Mapped["SubrepoProfile | None"] = relationship(
        "SubrepoProfile",
        back_populates="project",
        uselist=False,
        cascade="all, delete-orphan",
    )
