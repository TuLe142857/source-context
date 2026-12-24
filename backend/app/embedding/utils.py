"""Embedding data and text utilities."""

import re
from dataclasses import dataclass, field
from pathlib import Path

# Common non-semantic code stopwords to filter out from Identifiers
NOISE_STOPWORDS = {
    "dep",
    "col",
    "is",
    "in",
    "one",
    "all",
    "by",
    "at",
    "to",
    "or",
    "an",
    "if",
    "as",
    "do",
    "so",
    "my",
    "me",
    "we",
    "be",
    "on",
    "no",
    "self",
    "this",
    "none",
    "true",
    "false",
    "any",
    "str",
    "int",
    "dict",
    "list",
    "bool",
    "float",
    "val",
    "var",
    "def",
    "get",
    "set",
}


@dataclass(slots=True)
class EnrichedNodeData:
    """Enriched node metadata container ready for batch vector embedding."""

    workspace_id: int
    repo_id: int
    node_id: str
    node_type: str
    kind: str
    name: str
    file_path: str
    signature: str
    source_code: str
    docstring: str | None
    summary: str | None = None
    identifiers: list[str] = field(default_factory=list)
    formatted_embed_text: str | None = None
    embedding: list[float] | None = None
    scope_name: str | None = None


def is_valid_docstring(docstring: str | None, node_name: str) -> bool:
    """Determines whether a docstring provides useful context or should be omitted.

    Omits docstrings that are None, too short (< 25 chars), or merely repeat the function name.
    """
    if not docstring or not docstring.strip():
        return False

    clean_doc = docstring.strip().strip('"').strip("'").strip()
    if len(clean_doc) < 25:
        return False

    # Check if docstring merely restates function name (e.g. "Retrieve items.", "Get item by ID.")
    clean_name_words = set(re.findall(r"\w+", node_name.lower()))
    clean_doc_words = set(re.findall(r"\w+", clean_doc.lower()))

    # If docstring adds less than 3 unique non-name words, omit it
    extra_words = clean_doc_words - clean_name_words - NOISE_STOPWORDS
    return len(extra_words) >= 3


IGNORE_DIRS = {
    ".venv",
    "venv",
    "__pycache__",
    ".git",
    ".idea",
    ".pytest_cache",
    "build",
    "dist",
    "node_modules",
    ".gemini",
}


def scan_python_files(target_dir: Path) -> list[Path]:
    """Recursively scans a directory for Python files, skipping venv, git, and cache folders."""
    py_files: list[Path] = []
    if not target_dir.exists():
        return py_files

    if target_dir.is_file():
        if target_dir.suffix == ".py":
            py_files.append(target_dir)
        return py_files

    for path in target_dir.rglob("*.py"):
        if any(part in IGNORE_DIRS for part in path.parts):
            continue
        if path.is_file():
            py_files.append(path)

    return sorted(py_files)
