"""Build a project's call graph from a SCIP index.

Every file's UAST tree is already in Neo4j when this runs; SCIP supplies the name
resolution Tree-sitter cannot do on its own. Joining the two is purely positional: a
SCIP occurrence covers an *identifier*, while a UAST reference node covers the *whole*
expression around it, so an occurrence belongs to the node whose byte span contains it
and whose ``name`` it matches.

Both sides are therefore grouped by identifier text, and the walk collects two things
per file:

* which UAST node declares each symbol, and
* which symbol each reference node points at.

The edges are created only once every file has been visited, because a reference may
well point at a definition in a file that has not been read yet.
"""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from collections.abc import Iterator
from itertools import batched
from tempfile import SpooledTemporaryFile

from neomodel import db

from app.engine.scip.reader.index_reader import SymbolOccurrence, SymbolTable
from app.engine.scip.reader.position import LineIndex

from .files import StoredFile
from .model import DefinitionNodeModel, ReferenceNodeModel, UASTNodeModel

logger = logging.getLogger(__name__)

type OccurrenceEntry = tuple[int, int, SymbolOccurrence]
"""An occurrence with its range resolved to ``(start_byte, end_byte, occurrence)``."""

type NodesByName = dict[str, list[UASTNodeModel]]
"""UAST nodes of one file, grouped by their ``name``."""

type OccurrencesByName = dict[str, list[OccurrenceEntry]]
"""Occurrences of one document, grouped by the identifier text they cover."""


# Check each file independently so Neo4j never needs to join all pairs of files in the project.
_MERGE_REFERENCES = """
MATCH (p:Project {uid: $root_uid, status: 'BUILDING'})
WHERE p.uid < 0
UNWIND $edges AS edge
MATCH (a:Node {uid: edge[0]}), (b:Node {uid: edge[1]})
WHERE EXISTS {
    MATCH (p)-[:INCLUDES]->(src:File {uid: a.file_node_uid})
    USING INDEX src:File(uid)
}
AND EXISTS {
    MATCH (p)-[:INCLUDES]->(dst:File {uid: b.file_node_uid})
    USING INDEX dst:File(uid)
}
MERGE (a)-[:REFERENCE_TO]->(b)
RETURN count(a)
"""


def build_call_graph_for_project(
    root_uid: int,
    symbols: SymbolTable,
    files: dict[str, StoredFile],
) -> int:
    """Resolve references only among files just written for this project.

    Declarations can follow their callers. Buffer compact unresolved pairs on disk
    after the first MiB so a large project never retains all the reference models.
    """
    definitions: dict[str, str] = {}
    with SpooledTemporaryFile(max_size=1024 * 1024, mode="w+t", encoding="utf-8") as pending:
        for path in sorted(files):
            occurrences = symbols.occurrences_by_document.get(path)
            if not occurrences:
                continue
            for uid, symbol in file_references(files[path], occurrences, definitions):
                pending.write(json.dumps((uid, symbol)) + "\n")

        pending.seek(0)
        connected = 0
        for batch in batched(_resolved_edges(pending, definitions), 1000):
            rows, _ = db.cypher_query(_MERGE_REFERENCES, {"edges": list(batch), "root_uid": root_uid})
            if rows != [[len(batch)]]:
                raise RuntimeError(f"Incomplete reference batch for root {root_uid}")
            connected += len(batch)
    logger.info("Call graph for root %d: %d definitions, %d links", root_uid, len(definitions), connected)
    return connected


def file_references(
    file: StoredFile, occurrences: list[SymbolOccurrence], definitions: dict[str, str]
) -> Iterator[tuple[str, str]]:
    """Collect definition UIDs and stream the references in a single document."""
    nodes = _group_nodes_by_name(file.read_nodes().nodes)
    entries = _group_occurrences_by_name(occurrences, LineIndex(file.source()), file.path)
    _collect_definitions(nodes, entries, definitions)
    yield from _collect_references(nodes, entries)


def _resolved_edges(lines: Iterator[str], definitions: dict[str, str]) -> Iterator[tuple[str, str]]:
    for line in lines:
        uid, symbol = json.loads(line)
        target = definitions.get(symbol)
        if target and target != uid:
            yield uid, target


def _group_nodes_by_name(nodes: list[UASTNodeModel]) -> NodesByName:
    """Group UAST nodes by ``name``, dropping the unnamed ones.

    Args:
        nodes: Nodes of a single file.

    Returns:
        Identifier text -> the nodes carrying it.
    """

    grouped: NodesByName = defaultdict(list)
    for node in nodes:
        if node.name:
            grouped[node.name].append(node)
    return grouped


def _group_occurrences_by_name(
    occurrences: list[SymbolOccurrence],
    line_index: LineIndex,
    relative_path: str,
) -> OccurrencesByName:
    """Resolve every occurrence range to byte offsets and group by identifier text.

    SCIP counts characters from the start of a line while the UAST carries Tree-sitter
    byte offsets; the two only agree on pure ASCII, so the conversion always goes
    through ``LineIndex``.

    Args:
        occurrences: Occurrences the index reports for this document.
        line_index: Line table of the document's source.
        relative_path: Document path, used for logging.

    Returns:
        Identifier text -> the occurrences covering it.
    """

    grouped: OccurrencesByName = defaultdict(list)
    for occurrence in occurrences:
        try:
            start_byte, end_byte = line_index.range_to_bytes(occurrence.scip_range)
        except ValueError:
            logger.warning("Malformed SCIP range %s in %s", occurrence.scip_range, relative_path)
            continue

        name = line_index.slice_text(start_byte, end_byte)
        if name:
            grouped[name].append((start_byte, end_byte, occurrence))
    return grouped


def _collect_definitions(
    nodes_by_name: NodesByName,
    occurrences_by_name: OccurrencesByName,
    definition_by_symbol: dict[str, str],
) -> None:
    """Record which UAST node declares each symbol defined in this file.

    Args:
        nodes_by_name: The file's UAST nodes.
        occurrences_by_name: The file's occurrences.
        definition_by_symbol: Accumulator, updated in place.

    Returns:
        ``None``
    """

    for name, entries in occurrences_by_name.items():
        for start_byte, end_byte, occurrence in entries:
            if not occurrence.is_definition:
                continue

            node = _innermost_node_containing(nodes_by_name.get(name, []), start_byte, end_byte)
            if node is not None:
                # First definition wins: conditional definitions and @overload
                # legitimately produce several sites for one symbol.
                definition_by_symbol.setdefault(occurrence.symbol, node.uid)


def _collect_references(
    nodes_by_name: NodesByName,
    occurrences_by_name: OccurrencesByName,
) -> Iterator[tuple[str, str]]:
    """Yield reference UIDs paired with their document-qualified SCIP symbols."""
    for name, nodes in nodes_by_name.items():
        entries = occurrences_by_name.get(name)
        if not entries:
            continue

        for node in nodes:
            if not isinstance(node, ReferenceNodeModel):
                continue

            occurrence = _occurrence_inside(node, entries)
            if occurrence is not None:
                yield node.uid, occurrence.symbol


def _innermost_node_containing(nodes: list[UASTNodeModel], start_byte: int, end_byte: int) -> UASTNodeModel | None:
    """Smallest node covering the given span, declarations preferred.

    A definition identifier sits inside every enclosing node — a method's name is inside
    both its class node and its function node — so the innermost match is the one that
    actually declares it.

    Args:
        nodes: Candidates, already filtered to those carrying the right name.
        start_byte: Inclusive start of the identifier span.
        end_byte: Exclusive end of the identifier span.

    Returns:
        The declaring node, or ``None`` when no candidate covers the span.
    """

    candidates = [node for node in nodes if node.start_byte <= start_byte and end_byte <= node.end_byte]
    if not candidates:
        return None

    definitions = [node for node in candidates if isinstance(node, DefinitionNodeModel)]
    return min(definitions or candidates, key=lambda node: node.end_byte - node.start_byte)


def _occurrence_inside(node: UASTNodeModel, entries: list[OccurrenceEntry]) -> SymbolOccurrence | None:
    """First non-definition occurrence covered by ``node``.

    A reference node spans a whole expression (``CallNode`` for ``g.greet()`` starts at
    ``g``) while an occurrence covers only the identifier, so containment — not
    equality — is what links the two. Definition occurrences are excluded: ``self.name``
    in ``self.name = name`` *is* the definition site, and linking it would produce a
    self-loop.

    Args:
        node: The reference node being resolved.
        entries: Occurrences carrying the same identifier text as ``node``.

    Returns:
        The matching occurrence, or ``None`` when the index has none.
    """

    for start_byte, end_byte, occurrence in entries:
        if occurrence.is_definition:
            continue
        if node.start_byte <= start_byte and end_byte <= node.end_byte:
            return occurrence
    return None
