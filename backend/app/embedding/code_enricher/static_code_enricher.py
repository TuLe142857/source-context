"""Deterministic summaries and embedding text from persisted definitions."""

import re

from app.embedding.utils import EnrichedNodeData

from .base import CodeEnricher


class StaticCodeEnricher(CodeEnricher):
    """Enriches nodes from their AST metadata, docstring and source code, without calling an LLM.

    The summary is only stored. The embedding text is built separately and does not contain it.
    """

    def __init__(self, max_code_chars: int | None = 1500) -> None:
        """
        Args:
            max_code_chars (int | None, optional): Maximum number of source code characters
                in the embedding text. No limit if None. Defaults to 1500.
        """
        self.max_code_chars = max_code_chars

    def enrich_node(self, item: EnrichedNodeData) -> None:
        """Build a summary and searchable text using the persisted signature."""
        doc = self.clean_docstring(item.docstring)
        first_line = doc.splitlines()[0].strip() if doc else ""
        if len(first_line) > 10:
            item.summary = first_line
        elif item.node_type == "function" and item.scope_name:
            item.summary = f"{item.scope_name}.{item.signature}"
        else:
            item.summary = item.signature

        keywords = self.split_identifier(item.name)
        parts = [
            f"File: {item.file_path}",
            f"Scope: {item.scope_name}" if item.scope_name else None,
            f"Symbol: {item.node_type} {item.signature}",
            f"Keywords: {keywords}" if keywords else None,
            f"Docstring: {doc}" if doc else None,
            f"Code:\n{item.source_code[: self.max_code_chars]}" if item.source_code else None,
        ]
        item.formatted_embed_text = "\n".join(part for part in parts if part)

    @staticmethod
    def split_identifier(name: str) -> str:
        """Splits a snake_case, kebab-case or camelCase identifier into lowercase words.

        Args:
            name (str): Identifier such as 'get_current_user' or 'TokenPayload'.

        Returns:
            str: Space-separated words such as 'get current user' or 'token payload'.
        """
        words = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
        words = words.replace("_", " ").replace("-", " ")
        return " ".join(words.lower().split())

    @staticmethod
    def clean_docstring(docstring: str | None) -> str:
        """Removes the surrounding quotes and whitespace of a docstring.

        Args:
            docstring (str | None): Raw docstring, if any.

        Returns:
            str: Docstring content, empty if there is none.
        """
        if not docstring:
            return ""
        # strip() takes a set of characters: this removes any run of " and then of '
        return docstring.strip().strip('"').strip("'").strip()
