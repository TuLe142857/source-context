"""TypeScript language: parser of its own, scip-typescript and REST detection shared with
JavaScript.

``.tsx`` needs another grammar, so TSX is an internal language of its own (``tsx``): file
resolution returns it for ``.tsx`` files, while projects are only ever ``typescript``.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from app.domain.source_file import SOURCE_LANGUAGE_EXTENSIONS, SourceLanguage
from app.engine.language_spec import LanguageSpec

if TYPE_CHECKING:
    from tree_sitter import Language

    from app.engine.api_map.handlers import ApiHandler
    from app.engine.parser.uast import UASTConverter
    from app.engine.scip.indexer.sandbox import SCIPSandbox


class TypeScriptSpec(LanguageSpec):
    name = SourceLanguage.TYPESCRIPT.value
    extensions = tuple(
        extension
        for extension in SOURCE_LANGUAGE_EXTENSIONS[SourceLanguage.TYPESCRIPT]
        if extension != ".tsx"
    )
    """TypeScript extensions that do not contain JSX."""

    def tree_sitter_language(self) -> Language:
        from .parser import get_typescript_language

        return get_typescript_language()

    def converter(self) -> UASTConverter:
        from .parser import get_typescript_converter

        return get_typescript_converter()

    def scip_sandbox(self) -> SCIPSandbox | None:
        from app.engine.language.javascript.scip import make_node_sandbox

        return make_node_sandbox(self.name)

    def api_handlers(self) -> Sequence[ApiHandler]:
        from app.engine.language.javascript.api_map import get_rest_handler

        return (get_rest_handler(),)


class TsxSpec(TypeScriptSpec):
    name = "tsx"
    extensions = tuple(
        extension
        for extension in SOURCE_LANGUAGE_EXTENSIONS[SourceLanguage.TYPESCRIPT]
        if extension == ".tsx"
    )
    """Extensions requiring the TSX grammar."""

    def tree_sitter_language(self) -> Language:
        from .parser import get_tsx_language

        return get_tsx_language()

    def converter(self) -> UASTConverter:
        from .parser import get_tsx_converter

        return get_tsx_converter()

    def scip_sandbox(self) -> SCIPSandbox | None:
        return None  # indexed with its project, whose language is typescript


__all__ = ["TsxSpec", "TypeScriptSpec"]
