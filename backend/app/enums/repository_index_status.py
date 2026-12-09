"""Index status enums computed from indexing jobs; not stored in the database."""

from enum import StrEnum


class RepositoryIndexStatus(StrEnum):
    """Index status of a repository's head commit.

    Derived from the indexing job of ``(repo_id, head_commit_sha)``.
    """

    UNINDEXED = "UNINDEXED"
    INDEXING = "INDEXING"
    INDEXED = "INDEXED"
    OUTDATED = "OUTDATED"
    FAILED = "FAILED"


class ProjectIndexStatus(StrEnum):
    """Index status of one project, from its ``indexed_commit_sha``."""

    UNINDEXED = "UNINDEXED"
    INDEXED = "INDEXED"
    OUTDATED = "OUTDATED"
