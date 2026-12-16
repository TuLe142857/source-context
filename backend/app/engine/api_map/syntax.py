"""Extract only detector operands, binding targets and byte spans while a file is parsed.

Each fact is stored once, on its nearest persisted declaration or call. Integer
references are local to the file. No function bodies, source strings or parent
chains are serialized. The detector can follow a binding by SCIP span later.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import NotRequired, TypedDict

from tree_sitter import Node, Tree

from app.engine.graph.model import UASTNodeModel
from app.engine.parser.uast import UASTNode

type RawBinding = tuple[str, str, Node]
type Binding = tuple[str, str, Expression]
type Site = dict[str, Expression]


class Record(TypedDict):
    """JSON representation of one expression used by an API rule."""

    type: str
    start: int
    end: int
    definitions: NotRequired[list[tuple[int, int, str]]]
    site: NotRequired[dict[str, int]]
    scope: NotRequired[str]
    fields: NotRequired[dict[str, int]]
    items: NotRequired[list[int]]
    local: NotRequired[tuple[str, int]]


type ScopeBindings = dict[str, list[tuple[int, RawBinding]]]


class LocalBindings:
    """Index a lexical scope once per file and discard the index with its CST."""

    def __init__(self, collect: Callable[[str, Node], ScopeBindings]) -> None:
        self._collect = collect
        self._scopes: dict[int, ScopeBindings] = {}

    def lookup(self, path: str, scope: Node, name: str, before: int) -> RawBinding | None:
        """Prefer the last preceding assignment, otherwise the first declaration."""
        if scope.id not in self._scopes:
            self._scopes[scope.id] = self._collect(path, scope)
        found = self._scopes[scope.id].get(name)
        if not found:
            return None
        for start, bound in reversed(found):
            if start < before:
                return bound
        return found[0][1]


class SyntaxFacts:
    """Read the sparse expression records of a single file, without building trees."""

    def __init__(self, path: str, source: bytes, nodes: list[UASTNodeModel]) -> None:
        self.path = path
        self.source = source
        self.records: dict[int, Record] = {}
        self._definitions: dict[tuple[int, int], tuple[str, int]] = {}
        self._sites: list[tuple[int, dict[str, int]]] = []
        for node in nodes:
            for index, record in (node.metadata or {}).get("api_syntax", []):
                self.records[index] = record
                for start, end, kind in record.get("definitions", ()):
                    self._definitions[start, end] = (kind, index)
                if "site" in record:
                    self._sites.append((index, record["site"]))

    def sites(self) -> Iterator[Site]:
        """Yield captured sites in detector query order."""
        for _, site in sorted(self._sites):
            yield {key: Expression(self, ref) for key, ref in site.items()}

    def definition(self, start: int, end: int) -> Binding | None:
        """Look up the expression bound at a SCIP declaration span."""
        if bound := self._definitions.get((start, end)):
            return bound[0], self.path, Expression(self, bound[1])
        return None


@dataclass(frozen=True, slots=True)
class Expression:
    """A short-lived reference to one operand of an API rule."""

    facts: SyntaxFacts
    index: int

    @property
    def _record(self) -> Record:
        return self.facts.records[self.index]

    @property
    def type(self) -> str:
        """Grammar symbol used by the evaluator."""
        return self._record["type"]

    @property
    def start_byte(self) -> int:
        """Inclusive source offset."""
        return self._record["start"]

    @property
    def end_byte(self) -> int:
        """Exclusive source offset."""
        return self._record["end"]

    @property
    def scope(self) -> str:
        """Enclosing declaration names for a call or handler."""
        return self._record["scope"]

    @property
    def text(self) -> bytes:
        """Read the original bytes from the indexed version."""
        return self.facts.source[self.start_byte : self.end_byte]

    @property
    def named_children(self) -> list[Expression]:
        """Ordered operands of an argument list, string or other sequence."""
        return [Expression(self.facts, ref) for ref in self._record.get("items", ())]

    def child_by_field_name(self, name: str) -> Expression | None:
        """Return a named operand recorded during capture."""
        ref = self._record.get("fields", {}).get(name)
        return Expression(self.facts, ref) if ref is not None else None

    def local_binding(self) -> Binding | None:
        """Fall back to a same-file binding if SCIP has no resolution."""
        if bound := self._record.get("local"):
            return bound[0], self.facts.path, Expression(self.facts, bound[1])
        return None


def collect_facts(
    tree: Tree,
    root: UASTNode,
    path: str,
    sites: Iterable[dict[str, Node]],
    scope_name: Callable[[Node], str],
    definition: Callable[[str, Node], RawBinding | None],
    local_binding: Callable[[str, Node], RawBinding | None],
    fields: dict[str, tuple[str, ...]],
    sequences: frozenset[str],
) -> None:
    """Index potential exported bindings even in files with no HTTP calls."""
    if not root.children:
        return
    owners: dict[tuple[int, int], UASTNode] = {}
    pending = list(root.children)
    while pending:
        owner = pending.pop()
        owners[owner.start_byte, owner.end_byte] = owner
        pending.extend(owner.children)

    refs: dict[int, int] = {}
    operands: list[tuple[Node, Record]] = []

    def intern(node: Node) -> int:
        if node.id not in refs:
            refs[node.id] = len(operands)
            operands.append((node, {"type": node.type, "start": node.start_byte, "end": node.end_byte}))
        return refs[node.id]

    for site in sites:
        index = intern(site["site"])
        operands[index][1]["site"] = {name: intern(node) for name, node in site.items()}
        for name in ("site", "handler"):
            if name in site:
                operands[intern(site[name])][1]["scope"] = scope_name(site[name])

    stack = [tree.root_node]
    while stack:
        node = stack.pop()
        stack.extend(node.named_children)
        if node.type not in {"identifier", "property_identifier", "type_identifier"}:
            continue
        bound = definition(path, node)
        if bound is not None:
            kind, _, target = bound
            record = operands[intern(target)][1]
            record.setdefault("definitions", []).append((node.start_byte, node.end_byte, kind))
            if kind == "definition":
                record["scope"] = scope_name(target)

    # Interning appends new operands to this queue. Cyclic bindings refer back by index.
    for index, (node, record) in enumerate(operands):
        if node.type in fields:
            record["fields"] = {
                name: intern(child)
                for name in fields[node.type]
                if (child := node.child_by_field_name(name)) is not None
            }
        if node.type in sequences:
            record["items"] = [intern(child) for child in node.named_children]
        if bound := local_binding(path, node):
            kind, _, target = bound
            record["local"] = (kind, intern(target))
            if kind == "definition":
                operands[intern(target)][1]["scope"] = scope_name(target)
        # Some syntax (e.g. a decorator) is outside the UAST definition span.
        ancestor: Node | None = node
        while ancestor is not None and (ancestor.start_byte, ancestor.end_byte) not in owners:
            ancestor = ancestor.parent
        owner = owners[ancestor.start_byte, ancestor.end_byte] if ancestor is not None else root.children[0]
        owner.metadata.setdefault("api_syntax", []).append((index, record))
