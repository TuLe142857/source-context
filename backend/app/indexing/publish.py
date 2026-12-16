"""Move vector payloads before switching a whole repository in one Neo4j transaction."""

import json
import logging
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from time import perf_counter

from neomodel import db

from app.engine.graph.model import ProjectNodeModel
from app.indexing.stages import new_root_uid
from app.indexing.validation import verify_points
from app.infra.qdrant import QdrantVectorStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Graph:
    """Identity and expected point count of a graph before its UID changes."""

    uid: int
    element: str
    job: int
    sha: str
    points: int


@dataclass
class Change:
    """The three UIDs needed to diagnose a partially completed project switch."""

    project: int
    previous: Graph | None
    incoming: Graph | None
    retired: int | None = None


def read_graph(uid: int, status: str) -> Graph | None:
    """Read graph identity and candidate count, rejecting legacy or incompatible state."""
    rows, _ = db.cypher_query(
        """
        MATCH (p:Project {uid: $uid})
        RETURN elementId(p), p.status, p.indexing_job_id, p.commit_hash,
               COUNT { MATCH (p)-[:INCLUDES]->(f:File)
                       MATCH (n:Node {file_node_uid: f.uid}) WHERE n:Function OR n:TypeDefinition }
    """,
        {"uid": uid},
    )
    if not rows:
        return None
    element, actual, job, sha, points = rows[0]
    if actual != status or not job or not sha:
        raise RuntimeError(f"Expected graph {uid} in {status}, found {actual}")
    return Graph(uid, element, job, sha, points)


def _transition(graph: Graph, source: str, target: str, uid: int, now: float) -> None:
    rows, _ = db.cypher_query(
        """
        MATCH (p:Project {uid: $uid, status: $source, indexing_job_id: $job, commit_hash: $sha})
        WHERE elementId(p) = $element
        SET p.uid = $next, p.status = $target
        FOREACH (_ IN CASE WHEN $target = 'RETIRED' THEN [1] ELSE [] END | SET p.retired_at = $now)
        FOREACH (_ IN CASE WHEN $target = 'ACTIVE' THEN [1] ELSE [] END | SET p.published_at = $now)
        RETURN count(p)
    """,
        {**asdict(graph), "source": source, "next": uid, "target": target, "now": now},
    )
    if rows != [[1]]:
        raise RuntimeError(f"Graph {graph.uid} changed before {source} -> {target}")


class Publication:
    """One invocation, with no persistent version table or job-based graph selection."""

    def __init__(
        self, workspace_id: int, repo_id: int, job_id: int | None, task_id: str, store: QdrantVectorStore
    ) -> None:
        self.workspace_id = workspace_id
        self.repo_id = repo_id
        self.job_id = job_id
        self.task_id = task_id
        self.store = store
        self.changes: list[Change] = []

    def prepare(self, project: int, root: ProjectNodeModel | None = None) -> None:
        """Preflight both graphs before touching any active payload."""
        if project <= 0 or (root is None) != (self.job_id is None):
            raise ValueError("Invalid project or publication mode")
        previous = read_graph(project, "ACTIVE")
        if previous is None and self.store.has_root(project):
            raise RuntimeError(f"Unowned positive vectors for project {project}")
        incoming = None
        if root is not None:
            incoming = read_graph(root.uid, "BUILDING")
            if (
                root.uid >= 0
                or incoming is None
                or incoming.element != root.element_id
                or incoming.job != self.job_id
                or incoming.sha != root.commit_hash
            ):
                raise RuntimeError(f"Build identity mismatch for project {project}")
        for graph in (previous, incoming):
            if graph is not None:
                verify_points(self.store, self.workspace_id, self.repo_id, graph.uid, graph.job, graph.points)
        if previous or incoming:
            self.changes.append(Change(project, previous, incoming))

    def begin(self, barrier: str, *, reserved: set[int] | None = None) -> None:
        """Freeze all builds together, then reserve retirement UIDs and log before any payload write."""
        now = datetime.now(UTC).timestamp()
        if reserved is None:
            reserved = set()
        incoming = {c.incoming.uid for c in self.changes if c.incoming}
        reserved.update(incoming)
        if incoming:
            with db.transaction:
                for change in self.changes:
                    if change.incoming:
                        _transition(change.incoming, "BUILDING", "PUBLISHING", change.incoming.uid, now)
        for change in self.changes:
            if change.previous:
                change.retired = new_root_uid(self.store, reserved)
            logger.info(
                "publish_plan %s",
                json.dumps(
                    {
                        "workspace": self.workspace_id,
                        "repo": self.repo_id,
                        "job": self.job_id,
                        "task": self.task_id,
                        "barrier": barrier,
                        **asdict(change),
                    }
                ),
            )

    def move(self, *, old: bool) -> None:
        """Move one side for all projects. Never interleave old and incoming moves."""
        start = perf_counter()
        total = 0
        for c in self.changes:
            if old and c.previous and c.retired is not None:
                source, target, count = c.project, c.retired, c.previous.points
            elif not old and c.incoming:
                source, target, count = c.incoming.uid, c.project, c.incoming.points
            else:
                continue
            self.store.move_points(self.workspace_id, self.repo_id, source, target, count)
            total += count
            logger.info(
                "Moved vectors repo=%s task=%s source=%s target=%s points=%s",
                self.repo_id,
                self.task_id,
                source,
                target,
                count,
            )
        logger.info(
            "Vector move repo=%s task=%s side=%s points=%d seconds=%.6f",
            self.repo_id,
            self.task_id,
            "old" if old else "new",
            total,
            perf_counter() - start,
        )

    def swap(self) -> None:
        """Atomically retire each known previous root and activate each exact staged root."""
        _swap(self.changes)
        logger.info("Committed graph swap repo=%s job=%s task=%s", self.repo_id, self.job_id, self.task_id)


def _swap(changes: list[Change]) -> None:
    now = datetime.now(UTC).timestamp()
    with db.transaction:
        for change in changes:
            if change.previous:
                if change.retired is None:
                    raise RuntimeError("Retirement UID not allocated")
                _transition(change.previous, "ACTIVE", "RETIRED", change.retired, now)
            if change.incoming:
                _transition(change.incoming, "PUBLISHING", "ACTIVE", change.project, now)


def retire_projects(workspace_id: int, groups: dict[int, list[int]]) -> None:
    """Retire projects under the caller's mutation locks before SQL cascade."""
    if not any(groups.values()):
        return
    store = QdrantVectorStore()
    plans: list[Publication] = []
    for repo_id, projects in groups.items():
        plan = Publication(workspace_id, repo_id, None, "retire", store)
        for project_id in projects:
            plan.prepare(project_id)
        if plan.changes:
            plans.append(plan)
    reserved: set[int] = set()
    for plan in plans:
        plan.begin("retire", reserved=reserved)
    for plan in plans:
        plan.move(old=True)
    if plans:
        _swap([change for plan in plans for change in plan.changes])
