"""Bounded read-only views of the graph files used for API detection."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from functools import cached_property

from app.domain.source_file import SourceLanguage
from app.engine.graph.files import FileNodes, StoredFile
from app.engine.graph.model import ImportNodeModel
from app.engine.languages import get_language_registry
from app.engine.registry import LanguageRegistry
from app.engine.scip.reader.index_reader import SymbolTable
from app.engine.scip.reader.position import LineIndex
from app.engine.scip.reader.symbol import DescriptorSuffix, parse_symbol

from .syntax import SyntaxFacts


@dataclass
class _FileView:
    """Load each resource only when needed, evict them together."""

    file: StoredFile
    symbols: SymbolTable | None
    imports: dict[str, str] | None = None

    @cached_property
    def source(self) -> bytes:
        return self.file.source()

    @cached_property
    def graph(self) -> FileNodes:
        return self.file.read_nodes()

    @cached_property
    def lines(self) -> LineIndex:
        return LineIndex(self.source)

    @cached_property
    def syntax(self) -> SyntaxFacts:
        return SyntaxFacts(self.file.path, self.source, self.graph.nodes)

    @cached_property
    def spans(self) -> dict[tuple[int, int], str]:
        spans: dict[tuple[int, int], str] = {}
        if self.symbols is not None:
            for occurrence in self.symbols.occurrences_by_document.get(self.file.path, []):
                try:
                    span = self.lines.range_to_bytes(occurrence.scip_range)
                except ValueError:
                    continue
                spans.setdefault(span, occurrence.symbol)
        return spans


class ApiMapContext:
    """Keep at most two recent files for the caller and a cross-file lookup."""

    def __init__(
        self,
        project_id: int,
        files: dict[str, StoredFile],
        symbols: SymbolTable | None = None,
        registry: LanguageRegistry | None = None,
    ) -> None:
        self.registry = registry or get_language_registry()
        self.project_id = project_id
        self.files = files
        self.file_uids = {path: file.uid for path, file in files.items()}
        self.symbols = symbols
        self._views: OrderedDict[str, _FileView] = OrderedDict()

    def _view(self, path: str) -> _FileView:
        if path in self._views:
            self._views.move_to_end(path)
        else:
            if len(self._views) >= 2:
                self._views.popitem(last=False)
            self._views[path] = _FileView(self.files[path], self.symbols)
        return self._views[path]

    def nodes(self, path: str) -> FileNodes:
        """Read the selected file and direct parents in declaration order."""
        return self._view(path).graph

    def syntax(self, path: str) -> SyntaxFacts:
        """Read stored bindings and operands for this detector."""
        return self._view(path).syntax

    def source(self, path: str) -> bytes:
        """Read the matching source object for one file."""
        return self._view(path).source

    def text(self, path: str, start_byte: int, end_byte: int) -> str:
        """Decode a half-open byte span from the persisted source."""
        return self._view(path).source[start_byte:end_byte].decode("utf-8", errors="replace")

    def symbol_at(self, path: str, start_byte: int, end_byte: int) -> str | None:
        """Qualified SCIP symbol covering exactly this identifier span."""
        return self._view(path).spans.get((start_byte, end_byte))

    def definition_site(self, symbol: str) -> tuple[str, int, int] | None:
        """``(path, start_byte, end_byte)`` of the first definition of a *project* symbol.

        ``None`` for symbols defined outside the project, and for unresolved imports, which
        scip-python reports as plain references without any definition.
        """

        if self.symbols is None:
            return None
        sites = self.symbols.definitions.get(symbol)
        if not sites or sites[0].document_path not in self.file_uids:
            return None
        try:
            start, end = self._view(sites[0].document_path).lines.range_to_bytes(sites[0].scip_range)
        except (ValueError, OSError):
            return None
        return sites[0].document_path, start, end

    def scip_owner(self, path: str, start_byte: int, end_byte: int) -> str | None:
        """Tier A: owner of a called name according to SCIP, language independent.

        ``fastapi.routing/APIRouter#get().`` -> ``"fastapi.routing.APIRouter()"`` (a type owner is an
        instance); ``requests.api/get().`` -> ``"requests.api"``. ``None`` for locals, unknown and
        project symbols. Only descriptors are read: scip-python package names are unreliable.
        Gives something only when the indexing sandbox had the library installed.
        """

        symbol = self.symbol_at(path, start_byte, end_byte)
        if symbol is None or self.definition_site(symbol) is not None:
            return None
        parsed = parse_symbol(symbol)
        if not parsed.is_well_formed or len(parsed.descriptors) < 2:
            return None
        owner = parsed.descriptors[:-1]
        qualname = ".".join(descriptor.name for descriptor in owner)
        return f"{qualname}()" if owner[-1].suffix == DescriptorSuffix.TYPE else qualname

    # ------------------------------------------------------------------ imports

    def import_table(self, path: str) -> dict[str, str]:
        """Local name -> qualified name, from the file's ``ImportNodeModel``.

        ``import httpx as hx`` -> ``{"hx": "httpx"}``; ``import os.path`` -> ``{"os": "os"}``;
        ``from fastapi import APIRouter as R`` -> ``{"R": "fastapi.APIRouter"}``.
        JS/TS: ``import axios from "axios"`` and ``const axios = require("axios")`` -> ``{"axios":
        "axios"}`` (a default export stands for the module); ``import { Router } from "express"``
        -> ``{"Router": "express.Router"}``; ``import "./styles.css"`` binds nothing.
        """

        view = self._view(path)
        if view.imports is None:
            spec, _ = self.registry.resolve_file(path)
            python = spec.language == SourceLanguage.PYTHON
            table: dict[str, str] = {}
            for node in view.graph.nodes:
                if not isinstance(node, ImportNodeModel) or not node.module_path:
                    continue
                module = node.module_path
                if not node.imported_names:  # module form: `import a.b [as c]`, `import * as c`
                    alias = node.alias.get(module)
                    if alias is not None:
                        table[alias] = module
                    elif python:  # `import a.b` binds `a`
                        top = module.split(".")[0]
                        table[top] = top
                for name in node.imported_names:  # `from a import b [as c]`, `import { b }`
                    if name == "*":
                        continue
                    local = node.alias.get(name, name)
                    table[local] = module if name == "default" and not python else f"{module}.{name}"
            view.imports = table
        return view.imports
