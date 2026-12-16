"""Detect and anchor the APIs of the files saved by a single parse pass."""

from __future__ import annotations

import logging
from collections import Counter

from app.engine.graph.files import StoredFile
from app.engine.graph.model import ApiCallNodeModel, ApiEndpointNodeModel, ApiNodeModel
from app.engine.scip.reader.index_reader import SymbolTable

from .context import ApiMapContext
from .handlers.api_handler import Anchor, Detection, detection_confidence
from .persist import save_detections

logger = logging.getLogger(__name__)


def build_api_map_for_project(
    project_id: int,
    files: dict[str, StoredFile],
    symbols: SymbolTable | None = None,
    *,
    language: str,
    root_uid: int,
) -> dict[str, int] | None:
    """Index detected APIs, with None indicating no applicable detector.

    A supported source tree with no detections returns zero counts. Detector and
    storage errors propagate to the indexing job before replacing the API map.
    """
    ctx = ApiMapContext(project_id, files, symbols)
    detections = detect_apis(ctx)
    if detections is None:
        if files or not ctx.registry.has_api_detector(language):
            logger.info("API map skipped for project %s: no applicable detector", project_id)
            return None
        detections = []
    unanchored = save_detections(ctx, detections, root_uid)
    summary = summarize(detections)
    summary["anchored"] = len(detections) - unanchored
    summary["unanchored"] = unanchored
    logger.info("API map for project %s: %s", project_id, summary)
    return summary


def detect_apis(ctx: ApiMapContext) -> list[Detection] | None:
    """Merge detections, or return None if no handler applies to any file."""
    handlers = list(ctx.registry.detectors_for_files(ctx.file_uids))
    if not handlers:
        return None
    return merge_detections([detection for handler, paths in handlers for detection in handler.detect_api(ctx, paths)])


type DetectionKey = tuple[str, str, Anchor | str | None, str | None, str | None]


def _detection_key(node: ApiNodeModel, anchor: Anchor | None) -> DetectionKey:
    # REST signatures retain the HTTP method and full path including router prefixes
    # and parameter names. A target hint distinguishes hosts for outgoing calls.
    location = anchor if anchor is not None else node.file_node_uid
    hint = node.target_hint if isinstance(node, ApiCallNodeModel) else None
    return _role(node), node.protocol, location, node.signature, hint


def merge_detections(detections: list[Detection]) -> list[Detection]:
    """Merge by operation and location, keeping the most confident detection.

    A framework detection supersedes pattern results with the same protocol,
    role and code anchor, since it can account for router prefixes.
    """

    covered = {
        (_role(node), node.protocol, anchor)
        for node, anchor in detections
        if anchor is not None and _detector(node) == "framework"
    }
    best: dict[DetectionKey, Detection] = {}
    for node, anchor in detections:
        if _detector(node) != "framework" and (_role(node), node.protocol, anchor) in covered:
            continue
        key = _detection_key(node, anchor)
        kept = best.get(key)
        if kept is None or detection_confidence(node) > detection_confidence(kept[0]):
            best[key] = (node, anchor)
    return list(best.values())


def summarize(detections: list[Detection]) -> dict[str, int]:
    """Count detections by role and detector."""
    counts = Counter(f"{_role(node)}.{_detector(node)}" for node, _ in detections)
    counts["detections"] = len(detections)
    return dict(sorted(counts.items()))


def _role(node: ApiNodeModel) -> str:
    return "endpoint" if isinstance(node, ApiEndpointNodeModel) else "call"


def _detector(node: ApiNodeModel) -> str:
    return str((node.metadata or {}).get("detector", ""))
