"""JavaScript language: parser, scip-typescript and REST API detection.

The REST handler reads the whole family (javascript, typescript, tsx).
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


class JavaScriptSpec(LanguageSpec):
    name = SourceLanguage.JAVASCRIPT.value
    extensions = SOURCE_LANGUAGE_EXTENSIONS[SourceLanguage.JAVASCRIPT]

    def tree_sitter_language(self) -> Language:
        from .parser import get_language

        return get_language()

    def converter(self) -> UASTConverter:
        from .parser import get_converter

        return get_converter()

    def scip_sandbox(self) -> SCIPSandbox | None:
        from .scip import make_node_sandbox

        return make_node_sandbox(self.name)

    def api_handlers(self) -> Sequence[ApiHandler]:
        from .api_map import get_rest_handler

        return (get_rest_handler(),)


__all__ = ["JavaScriptSpec"]
