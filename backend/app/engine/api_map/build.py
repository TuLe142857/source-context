"""Detect the APIs of one project and store them.

Detection (``detect_apis``) only reads: file sources (from S3), their CST and UAST, and the SCIP
index, all through ``ApiMapContext``. Writing to Neo4j happens in ``persist.save_detections``.
"""

from __future__ import annotations

import logging
from collections import Counter

from app.engine.graph.model import ApiEndpointNodeModel, ApiNodeModel
from app.engine.language_registry import get_language_registry
from app.engine.scip.proto import scip_pb2 as scip
from app.engine.scip.reader.index_reader import normalize_document_path, read_index

from .context import ApiMapContext
from .handlers.api_handler import ApiHandler, Detection, detection_confidence
from .persist import save_detections

logger = logging.getLogger(__name__)


def build_api_map_for_project(
    project_id: int,
    project_node_uid: int,
    file_uids: dict[str, str],
    index: scip.Index | None = None,
) -> dict[str, int]:
    """Detect the APIs of one project and store them under its project node.

    Args:
        project_id: Postgres ``projects.id``, kept on every API node as ``project_id``.
        project_node_uid: ``uid`` of the ``ProjectNodeModel`` whose UAST is already in Neo4j
            and that will own the API nodes: during indexing, the temporary one of the job.
        file_uids: Relative path -> ``FileNodeModel.uid`` of the files saved in this run, so
            stale File nodes left by earlier runs are never picked up.
        index: SCIP index of the project; ``None`` degrades to same-file resolution.

    Returns:
        Counts per role and detector, for logging.
    """

    ctx = ApiMapContext(
        project_id,
        {normalize_document_path(path): uid for path, uid in file_uids.items()},
        read_index(index) if index is not None else None,
    )
    detections = detect_apis(ctx)
    save_detections(ctx, project_node_uid, detections)
    summary = summarize(detections)
    logger.info("API map for project %s: %s", project_id, summary)
    return summary


def detect_apis(ctx: ApiMapContext) -> list[Detection]:
    """Run every registered handler on the languages of the project, then merge the results."""

    registry = get_language_registry().api_registry
    handlers: list[ApiHandler] = []  # a handler serving several languages runs once
    for language in sorted(ctx.languages() & registry.languages()):
        for handler in registry.handlers_for(language):
            if handler not in handlers:
                handlers.append(handler)
    detections: list[Detection] = []
    for handler in handlers:
        detections += handler.detect_api(ctx)
    return merge_detections(detections)


def merge_detections(detections: list[Detection]) -> list[Detection]:
    """Framework detections win: a pattern detection whose anchor (for the same role) a framework
    detection already covers is dropped; duplicates by identity (``api_uid``, held in ``uid`` until
    the nodes are saved) keep the most confident one."""

    covered = {
        (_role(node), anchor)
        for node, anchor in detections
        if anchor is not None and _detector(node) == "framework"
    }
    best: dict[str, Detection] = {}
    for node, anchor in detections:
        if _detector(node) != "framework" and (_role(node), anchor) in covered:
            continue
        kept = best.get(node.uid)
        if kept is None or detection_confidence(node) > detection_confidence(kept[0]):
            best[node.uid] = (node, anchor)
    return list(best.values())


def summarize(detections: list[Detection]) -> dict[str, int]:
    counts = Counter(f"{_role(node)}.{_detector(node)}" for node, _ in detections)
    counts["anchored"] = sum(anchor is not None for _, anchor in detections)
    return dict(sorted(counts.items()))


def _role(node: ApiNodeModel) -> str:
    return "endpoint" if isinstance(node, ApiEndpointNodeModel) else "call"


def _detector(node: ApiNodeModel) -> str:
    return str((node.metadata or {}).get("detector", ""))
