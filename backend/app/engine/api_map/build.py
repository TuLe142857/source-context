"""Detect and anchor the APIs of the files saved by a single parse pass."""

from __future__ import annotations

import logging
from collections import Counter

from app.engine.graph.files import StoredFile
from app.engine.graph.model import ApiEndpointNodeModel, ApiNodeModel
from app.engine.scip.reader.index_reader import SymbolTable

from .context import ApiMapContext
from .handlers.api_handler import Detection, detection_confidence
from .persist import save_detections

logger = logging.getLogger(__name__)


def build_api_map_for_project(
    project_id: int,
    files: dict[str, StoredFile],
    symbols: SymbolTable | None = None,
) -> dict[str, int]:
    """Detect APIs using saved file versions and the call graph's symbol table."""
    ctx = ApiMapContext(project_id, files, symbols)
    detections = detect_apis(ctx)
    save_detections(ctx, detections)
    summary = summarize(detections)
    logger.info("API map for project %s: %s", project_id, summary)
    return summary


def detect_apis(ctx: ApiMapContext) -> list[Detection]:
    """Run every registered handler on the languages of the project, then merge the results."""

    detections: list[Detection] = []
    for handler, paths in ctx.registry.detectors_for_files(ctx.file_uids):
        detections.extend(handler.detect_api(ctx, paths))
    return merge_detections(detections)


def merge_detections(detections: list[Detection]) -> list[Detection]:
    """Framework detections win: a pattern detection whose anchor (for the same role) a framework
    detection already covers is dropped; duplicates by uid keep the most confident one."""

    covered = {
        (_role(node), anchor) for node, anchor in detections if anchor is not None and _detector(node) == "framework"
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
