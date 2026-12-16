"""Language capabilities shared by parsing, project indexing and API detection."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path
from typing import TYPE_CHECKING

from tree_sitter import Language, Parser

from app.domain.source_file import SOURCE_LANGUAGE_EXTENSIONS, SourceLanguage
from app.engine.parser import UnsupportedLanguageError
from app.engine.parser.uast import BaseUASTConverter, LanguageAdapter

if TYPE_CHECKING:
    from app.engine.api_map.handlers import ApiHandler
    from app.engine.scip.indexer.sandbox import SCIPSandbox


@dataclass(frozen=True, slots=True, kw_only=True)
class ParserSpec:
    """One grammar and its matching UAST adapter, selected by file name."""

    name: str
    extensions: tuple[str, ...]
    language_factory: Callable[[], Language]
    adapter_factory: Callable[[], LanguageAdapter]
    filename_patterns: tuple[str, ...] = ()

    def parser(self) -> Parser:
        """Create a parser for this use of the cached grammar."""
        return Parser(self.language_factory())

    def converter(self) -> BaseUASTConverter:
        """Build the converter only when the file needs UAST output."""
        return BaseUASTConverter(self.adapter_factory())


@dataclass(frozen=True, slots=True)
class DetectorSpec:
    """A stable key and a factory for a project-local API detector."""

    key: str
    factory: Callable[[], ApiHandler]


@dataclass(frozen=True, slots=True, kw_only=True)
class LanguageSpec:
    """A public source language with one or more syntax variants."""

    language: SourceLanguage
    variants: tuple[ParserSpec, ...]
    scip: SCIPSandbox | None = None
    detectors: tuple[DetectorSpec, ...] = ()


type FileMatch = tuple[LanguageSpec, ParserSpec]


class LanguageRegistry:
    """Validate language declarations once and resolve capabilities without storing job data."""

    def __init__(self, specs: Sequence[LanguageSpec]) -> None:
        self._languages: dict[str, LanguageSpec] = {}
        self._extensions: dict[str, FileMatch] = {}
        self._patterns: dict[str, FileMatch] = {}
        detectors: dict[str, DetectorSpec] = {}
        variants: set[str] = set()
        for spec in specs:
            if spec.language in self._languages:
                raise ValueError(f"Duplicate language: {spec.language}")
            self._languages[spec.language] = spec
            for variant in spec.variants:
                name = variant.name.casefold()
                if name in variants:
                    raise ValueError(f"Duplicate parser variant: {name}")
                variants.add(name)
                self._register_rules(spec, variant)
            extensions = {ext.casefold() for variant in spec.variants for ext in variant.extensions}
            expected = set(SOURCE_LANGUAGE_EXTENSIONS[spec.language])
            if extensions != expected:
                raise ValueError(f"Extension mismatch for {spec.language}: {sorted(extensions ^ expected)}")
            local_keys: set[str] = set()
            for detector in spec.detectors:
                existing = detectors.get(detector.key)
                if detector.key in local_keys or (existing is not None and existing != detector):
                    raise ValueError(f"Conflicting detector key: {detector.key}")
                local_keys.add(detector.key)
                detectors[detector.key] = detector
        self.detectors: tuple[DetectorSpec, ...] = tuple(detectors.values())

    def _register_rules(self, spec: LanguageSpec, variant: ParserSpec) -> None:
        for suffix in variant.extensions:
            extension = suffix.casefold()
            if extension in self._extensions:
                raise ValueError(f"Duplicate extension: {extension}")
            self._extensions[extension] = (spec, variant)
        for pattern in variant.filename_patterns:
            normalized = pattern.casefold()
            if normalized in self._patterns:
                raise ValueError(f"Duplicate filename pattern: {pattern}")
            self._patterns[normalized] = (spec, variant)

    def resolve_file(self, filename: str) -> FileMatch:
        """Resolve a file to its public language and unique grammar.

        Raises:
            UnsupportedLanguageError: No rule accepts the file.
            ValueError: Different grammars accept the same file.
        """
        path = Path(filename)
        match = self._extensions.get(path.suffix.casefold())
        for pattern, candidate in self._patterns.items():
            if fnmatchcase(path.name.casefold(), pattern):
                if match is not None and match != candidate:
                    raise ValueError(f"Ambiguous language rules for {filename}: {match[1].name}, {candidate[1].name}")
                match = candidate
        if match is None:
            raise UnsupportedLanguageError(f"No supported language for file: {filename}")
        return match

    def get_sandbox(self, language: str) -> SCIPSandbox | None:
        """Look up the optional SCIP configuration by project language."""
        spec = self._languages.get(language.casefold())
        return spec.scip if spec else None

    def has_api_detector(self, language: str) -> bool:
        """Report whether the project language supports API detection."""
        spec = self._languages.get(language.casefold())
        return bool(spec and spec.detectors)

    def detectors_for_files(self, paths: Iterable[str]) -> Iterable[tuple[ApiHandler, list[str]]]:
        """Group supported files by detector so shared handlers see the entire family."""
        groups: dict[str, list[str]] = {}
        for path in sorted(paths):
            try:
                spec, _ = self.resolve_file(path)
            except UnsupportedLanguageError:
                continue
            for detector in spec.detectors:
                groups.setdefault(detector.key, []).append(path)
        for detector in self.detectors:
            if detector.key in groups:
                yield detector.factory(), groups[detector.key]
