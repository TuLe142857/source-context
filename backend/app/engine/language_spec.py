"""Contract every supported language implements: one class per language gives the engine its
parser (tree-sitter grammar + UAST converter), its SCIP indexer and its API map handlers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from fnmatch import fnmatch
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from tree_sitter import Language

    from app.engine.api_map.handlers import ApiHandler
    from app.engine.parser.uast import UASTConverter
    from app.engine.scip.indexer.sandbox import SCIPSandbox


class LanguageSpec(ABC):
    """A language of the engine.

    Implementations import their feature modules inside the methods: the API map modules import
    the engine packages that read the registry, and grammars or Docker are only loaded when used.
    """

    name: ClassVar[str]
    """Language name. Always lowercase."""

    extensions: ClassVar[tuple[str, ...]] = ()
    """File extensions of the language."""

    filename_patterns: ClassVar[tuple[str, ...]] = ()
    """``fnmatch`` patterns of file names of the language."""

    def match(self, filename: str) -> bool:
        """
        Check if filename matches this language (extensions, patterns).
        Args:
            filename: filename to check. Filename can include directory and separator

        Returns: `true` if filename matches this language, else `false`

        """
        path = Path(filename)
        match_pattern = any(
            [fnmatch(path.name, pattern) for pattern in self.filename_patterns]
        )
        match_extension = path.suffix in self.extensions
        return match_pattern or match_extension

    # ------------------------------------------------------------------ parser

    @abstractmethod
    def tree_sitter_language(self) -> Language:
        """Tree-sitter grammar of the language."""

    @abstractmethod
    def converter(self) -> UASTConverter:
        """Converter from the tree-sitter CST to the UAST."""

    # ------------------------------------------------------------------ scip

    def scip_sandbox(self) -> SCIPSandbox | None:
        """Sandbox running the SCIP indexer of the language, ``None`` when there is none.

        Building a sandbox checks its Docker images, so the registry builds them once, together.
        """

        return None

    # ------------------------------------------------------------------ api map

    def api_handlers(self) -> Sequence[ApiHandler]:
        """API handlers reading files of this language.

        A handler serving a family of languages is returned by each of them as the same
        instance: the registry keeps it once.
        """

        return ()
