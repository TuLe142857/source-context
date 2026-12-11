"""Build a project's graph aside, then swap it in.

An indexing job never writes into the graph readers see. For every project it creates a
temporary ``ProjectNodeModel`` with a random negative ``uid`` and status ``building``, and
every step writes under it. Readers always start from ``Project {uid: <projects.id>}``, so
they keep reading the previous graph meanwhile.

When every step of the job succeeded, ``publish_project_builds`` swaps all the projects of
the job in one transaction: the graph in use gets a random negative ``uid`` and status
``retired``, the new one takes the Postgres id and status ``in_use``. Only two nodes per
project change; Files, Nodes and API nodes hang under them and move along.

When the job fails, ``fail_project_builds`` marks its graphs ``failed``.

Nothing here deletes data. The garbage collector (``app/engine/graph/gc.py``, run by
``collect_garbage_task``) removes ``retired`` and ``failed`` graphs with their Files, Nodes
and API nodes. Not collected yet: ``building`` graphs whose ``job_id`` is no longer
``PROCESSING`` (the worker died), and ``in_use`` graphs whose ``uid`` is no longer a Postgres
project.
"""

from __future__ import annotations

import logging
import secrets
from collections.abc import Iterable
from datetime import UTC, datetime

from neomodel import db

from .model import ProjectGraphStatus, ProjectNodeModel

logger = logging.getLogger(__name__)

_PUBLISH = """
MATCH (new:Project {uid: $build_uid, status: $building})
OPTIONAL MATCH (old:Project {uid: $project_id})
WITH new, old
WHERE old IS NULL OR old.started_at IS NULL OR old.started_at < new.started_at
FOREACH (o IN CASE WHEN old IS NULL THEN [] ELSE [old] END |
    SET o.uid = $retired_uid, o.status = $retired, o.retired_at = $now)
SET new.uid = $project_id, new.status = $in_use, new.published_at = $now
RETURN new.uid
"""
"""Swap one project. The graph in use is renamed first: ``Project.uid`` is unique. A graph
only replaces an older one, so a job that outlived a newer job cannot bring stale data back;
graphs written before ``started_at`` existed count as older than any build."""

_FAIL = """
MATCH (p:Project {status: $building}) WHERE p.uid IN $build_uids
SET p.status = $failed, p.failed_at = $now
"""


class StaleBuildError(Exception):
    """A newer graph is already in use, or the build is no longer ``building``."""


def _temporary_uid() -> int:
    """Random negative ``ProjectNodeModel.uid``: Postgres ids are positive, so it never
    clashes with a project in use."""

    return -secrets.randbits(62) - 1


def now_timestamp() -> float:
    """Current time as ``DateTimeProperty`` stores it: seconds since the epoch, UTC."""

    return datetime.now(UTC).timestamp()


def start_project_build(project_id: int, job_id: int, commit_hash: str) -> int:
    """Create the temporary ``ProjectNodeModel`` an indexing job writes a project's graph under.

    Args:
        project_id: Postgres ``projects.id``.
        job_id: ``IndexingJob.id`` of the job.
        commit_hash: Commit the graph is built from.

    Returns:
        ``uid`` of the new node, negative.
    """

    build = ProjectNodeModel(
        uid=_temporary_uid(),
        status=ProjectGraphStatus.BUILDING.value,
        project_id=project_id,
        job_id=job_id,
        commit_hash=commit_hash,
        started_at=datetime.now(UTC),
    ).save()
    logger.info("Project %d: building graph %d (job %d)", project_id, build.uid, job_id)
    return int(build.uid)


def publish_project_builds(builds: dict[int, int]) -> None:
    """Make the graphs built by a job the ones readers see, all or none.

    Args:
        builds: Postgres ``projects.id`` -> ``uid`` of its ``building`` graph.

    Raises:
        StaleBuildError: when one project cannot be swapped; nothing is swapped then.
    """

    now = now_timestamp()
    with db.transaction:
        for project_id, build_uid in builds.items():
            rows, _ = db.cypher_query(
                _PUBLISH,
                {
                    "build_uid": build_uid,
                    "project_id": project_id,
                    "retired_uid": _temporary_uid(),
                    "now": now,
                    "building": ProjectGraphStatus.BUILDING.value,
                    "retired": ProjectGraphStatus.RETIRED.value,
                    "in_use": ProjectGraphStatus.IN_USE.value,
                },
            )
            if not rows:
                raise StaleBuildError(
                    f"Graph {build_uid} of project {project_id} cannot be published: "
                    "a newer graph is in use, or it is no longer building"
                )
    logger.info("Published graphs of projects %s", sorted(builds))


def fail_project_builds(build_uids: Iterable[int]) -> None:
    """Mark the graphs of a failed job ``failed``; those already swapped in are left alone.

    Args:
        build_uids: ``uid`` of the job's ``building`` graphs.
    """

    db.cypher_query(
        _FAIL,
        {
            "build_uids": list(build_uids),
            "building": ProjectGraphStatus.BUILDING.value,
            "failed": ProjectGraphStatus.FAILED.value,
            "now": now_timestamp(),
        },
    )
