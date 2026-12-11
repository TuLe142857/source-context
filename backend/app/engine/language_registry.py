"""Registry of the languages of the engine: every per-language feature is looked up here."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from functools import cached_property, lru_cache
from typing import TYPE_CHECKING

from tree_sitter import Language, Parser

from app.engine.language.javascript import JavaScriptSpec
from app.engine.language.python import PythonSpec
from app.engine.language.typescript import TsxSpec, TypeScriptSpec
from app.engine.language_spec import LanguageSpec
from app.engine.parser.exc import UnsupportedLanguageError
from app.engine.parser.uast import UASTConverter

if TYPE_CHECKING:
    from app.engine.api_map.api_registry import ApiRegistry
    from app.engine.api_map.handlers import ApiHandler
    from app.engine.scip.indexer.sandbox import SCIPSandbox


class LanguageRegistry:
    def __init__(self, specs: Sequence[LanguageSpec]):
        language_names = [spec.name for spec in specs]
        language_patterns = [
            pattern for spec in specs for pattern in spec.filename_patterns
        ]
        language_extensions = [
            extension for spec in specs for extension in spec.extensions
        ]

        if len(language_names) != len(set(language_names)):
            duplicates = [
                name for name, count in Counter(language_names).items() if count > 1
            ]
            raise ValueError(f"Duplicate language names: {duplicates}")

        if len(language_patterns) != len(set(language_patterns)):
            duplicates = [
                name for name, count in Counter(language_patterns).items() if count > 1
            ]
            raise ValueError(f"Duplicate language patterns: {duplicates}")
        if len(language_extensions) != len(set(language_extensions)):
            duplicates = [
                name
                for name, count in Counter(language_extensions).items()
                if count > 1
            ]
            raise ValueError(f"Duplicate language extensions: {duplicates}")

        self._specs: dict[str, LanguageSpec] = {spec.name: spec for spec in specs}
        self._supported_languages: Sequence[str] = tuple(language_names)
        self._supported_file_patterns: Sequence[str] = tuple(language_patterns)
        self._supported_file_extensions = tuple(language_extensions)
        self._languages_cache: dict[str, Language] = {}

    @property
    def supported_languages(self) -> Sequence[str]:
        return self._supported_languages

    @property
    def supported_file_patterns(self) -> Sequence[str]:
        return self._supported_file_patterns

    @property
    def supported_file_extensions(self) -> Sequence[str]:
        return self._supported_file_extensions

    @property
    def specs(self) -> Mapping[str, LanguageSpec]:
        """
        Returns:
            Mapping[language_name, LanguageSpec]
        """
        return self._specs

    def get_spec(self, lang_name: str) -> LanguageSpec:
        """
        Get the spec of a language.

        Raises:
            UnsupportedLanguageError
        """
        spec = self._specs.get(lang_name)
        if spec is None:
            raise UnsupportedLanguageError(f"Unsupported Language {lang_name}")
        return spec

    def resolve_language_name(self, filename: str) -> str:
        """
        Resolve the language name from the filename.

        Args:
            filename: filename to resolve.

        Returns:
            language name as string

        Raises:
            UnsupportedLanguageError

        """
        for language_name, spec in self._specs.items():
            if spec.match(filename):
                return language_name
        raise UnsupportedLanguageError(
            f"No Supported Language for file name: {filename}"
        )

    # ------------------------------------------------------------------ parser

    def get_language(self, lang_name: str) -> Language:
        """
        Get tree-sitter Language object for language name.

        Raises:
            UnsupportedLanguageError

        """
        spec = self.get_spec(lang_name)
        language = self._languages_cache.get(lang_name)
        if language is None:
            language = spec.tree_sitter_language()
            self._languages_cache[lang_name] = language
        return language

    def get_language_for_file(self, filename: str) -> Language:
        """
        Get tree-sitter Language object for filename.

        Raises:
            UnsupportedLanguageError

        """
        return self.get_language(self.resolve_language_name(filename))

    def get_parser(self, lang_name: str) -> Parser:
        """
        Get tree-sitter Parser by language name.

        Raises:
            UnsupportedLanguageError

        """
        return Parser(self.get_language(lang_name))

    def get_parser_for_file(self, filename: str) -> Parser:
        """
        Get tree-sitter Parser by filename.

        Raises:
            UnsupportedLanguageError

        """
        return self.get_parser(self.resolve_language_name(filename))

    def get_converter(self, lang_name: str) -> UASTConverter:
        """
        Get UASTConverter by language name.

        Raises:
            UnsupportedLanguageError

        """
        return self.get_spec(lang_name).converter()

    def get_converter_for_file(self, filename: str) -> UASTConverter:
        """
        Get UASTConverter by filename.

        Raises:
            UnsupportedLanguageError

        """
        return self.get_converter(self.resolve_language_name(filename))

    # ------------------------------------------------------------------ scip

    @cached_property
    def _scip_sandboxes(self) -> dict[str, SCIPSandbox]:
        """Every sandbox, built together: building one checks its Docker images."""

        sandboxes: dict[str, SCIPSandbox] = {}
        for spec in self._specs.values():
            sandbox = spec.scip_sandbox()
            if sandbox is not None:
                sandboxes[sandbox.language] = sandbox
        return sandboxes

    def get_scip_sandbox(self, language: str) -> SCIPSandbox | None:
        """SCIP sandbox of a project language, ``None`` when the language has none."""

        return self._scip_sandboxes.get(language)

    # ------------------------------------------------------------------ api map

    @cached_property
    def api_registry(self) -> ApiRegistry:
        """Every API handler of the registered languages, each handler once."""

        # not at module level: app.engine.api_map imports this module
        from app.engine.api_map.api_registry import ApiRegistry

        handlers: list[ApiHandler] = []
        for spec in self._specs.values():
            for handler in spec.api_handlers():
                if handler not in handlers:
                    handlers.append(handler)
        return ApiRegistry(handlers)


@lru_cache
def get_language_registry() -> LanguageRegistry:
    """Return the active language registry.

    Public source-language support:
    - Python
    - JavaScript
    - TypeScript

    TypeScript and TSX use separate internal languages (one grammar each).
    """

    return LanguageRegistry(
        [PythonSpec(), JavaScriptSpec(), TypeScriptSpec(), TsxSpec()],
    )
