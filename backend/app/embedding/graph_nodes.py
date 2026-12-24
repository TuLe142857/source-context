"""Yield embedding inputs from persisted definitions, one source file at a time."""

import re
from collections import defaultdict
from collections.abc import Iterable, Iterator

from app.engine.graph.files import StoredFile
from app.engine.graph.model import FunctionNodeModel, TypeDefinitionNodeModel, UASTNodeModel, VariableNodeModel

from .utils import NOISE_STOPWORDS, EnrichedNodeData


def _identifiers(target: UASTNodeModel, children: dict[str, list[UASTNodeModel]]) -> list[str]:
    tokens: set[str] = set()
    pending = [target]
    while pending:
        node = pending.pop()
        if node.name:
            tokens.add(node.name)
        if isinstance(node, VariableNodeModel) and node.data_type:
            tokens.add(node.data_type)
        if isinstance(node, FunctionNodeModel) and node.return_type:
            tokens.add(node.return_type)
        if isinstance(node, TypeDefinitionNodeModel):
            tokens.update(node.base_types or ())
        pending.extend(children.get(node.uid, ()))

    terms: set[str] = set()
    for token in tokens:
        text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", token).replace("_", " ")
        words = [w for w in text.lower().split() if len(w) >= 2 and w not in NOISE_STOPWORDS and not w.isdigit()]
        if len(words) > 1:
            terms.add(" ".join(words))
        terms.update(words)
    return sorted(terms)


def _file_candidates(file: StoredFile, workspace_id: int, repo_id: int) -> Iterator[EnrichedNodeData]:
    graph = file.read_nodes()
    children: dict[str, list[UASTNodeModel]] = defaultdict(list)
    for node in graph.nodes:
        if parent := graph.parents.get(node.uid):
            children[parent.uid].append(node)

    source: bytes | None = None
    for node in graph.nodes:
        if not isinstance(node, FunctionNodeModel | TypeDefinitionNodeModel):
            continue
        if source is None:
            source = file.source()
        if not node.signature or not 0 <= node.start_byte <= node.end_byte <= len(source):
            raise ValueError(f"Invalid definition {node.uid} in {file.path}")
        parent = graph.parents.get(node.uid)
        while parent is not None and not (isinstance(parent, TypeDefinitionNodeModel) and parent.name):
            parent = graph.parents.get(parent.uid)
        yield EnrichedNodeData(
            workspace_id=workspace_id,
            repo_id=repo_id,
            node_id=node.uid,
            node_type=node.node_type,
            kind=node.kind,
            name=node.name or "",
            file_path=file.path,
            signature=node.signature,
            source_code=source[node.start_byte : node.end_byte].decode("utf-8", errors="replace"),
            docstring=node.docstring,
            identifiers=_identifiers(node, children),
            scope_name=parent.name if parent is not None else None,
        )


def graph_candidates(files: Iterable[StoredFile], workspace_id: int, repo_id: int) -> Iterator[EnrichedNodeData]:
    """Release source and node models before reading the next file."""
    for file in files:
        yield from _file_candidates(file, workspace_id, repo_id)
