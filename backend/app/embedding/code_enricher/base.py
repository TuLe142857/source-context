from abc import ABC, abstractmethod
from pathlib import Path
import re

from app.engine.parser.uast import (
    ContainerNode,
    FunctionNode,
    TypeDefinitionNode,
    UASTNode,
    VariableNode,
)
from app.embedding.utils import EnrichedNodeData

# Common non-semantic code stopwords to filter out from identifiers
NOISE_STOPWORDS = frozenset(
    {
        "dep", "col", "is", "in", "one", "all", "by", "at", "to", "or", "an", "if",
        "as", "do", "so", "my", "me", "we", "be", "on", "no", "self", "this", "none",
        "true", "false", "any", "str", "int", "dict", "list", "bool", "float", "val",
        "var", "def", "get", "set",
    }
)  # fmt: skip


class CodeEnricher(ABC):
    """Turns a UAST node into the data needed to embed and store it."""

    @abstractmethod
    def enrich_node(
            self,
            source_node: UASTNode,
            target_node: UASTNode,
            file_path: Path | str,
            workspace_id: int,
            branch_id: int
    ) -> EnrichedNodeData:
        """Builds the enriched data of a node, including its summary and embedding text.

        Args:
            source_node (UASTNode): Root node of the file that contains the target node.
            target_node (UASTNode): Node to enrich.
            file_path (Path | str): Path to the source file. Read only when source_node has no source bytes.
            workspace_id (int): Target workspace ID.
            branch_id (int): Target branch ID.

        Returns:
            EnrichedNodeData: Enriched data of the target node. Its embedding is not set.
        """

    @staticmethod
    def extract_source_code(
            source_node: UASTNode,
            target_node: UASTNode,
            file_path: Path | str,
    ) -> str:
        """Extracts the source code of a node using its byte offsets.

        Args:
            source_node (UASTNode): Root node of the file that contains the target node.
            target_node (UASTNode): Node to extract the source code of.
            file_path (Path | str): Path to the source file. Read only when source_node has no source bytes.

        Returns:
            str: Source code of the node, or a placeholder comment if it is unavailable.
        """
        path = Path(file_path)
        source_bytes: bytes | None = None

        if isinstance(source_node, ContainerNode) and source_node.source_bytes:
            source_bytes = source_node.source_bytes
        elif path.exists() and path.is_file():
            source_bytes = path.read_bytes()

        if source_bytes is not None and target_node.end_byte > target_node.start_byte:
            extracted = source_bytes[target_node.start_byte : target_node.end_byte]
            return extracted.decode("utf-8", errors="replace")

        return f"# [Source code unavailable for {target_node.name}]"

    @staticmethod
    def extract_node_signature(node: UASTNode) -> str:
        """Extracts the signature of a function or type definition.

        Args:
            node (UASTNode): Node to extract the signature of.

        Returns:
            str: Signature such as 'async def run(x: int) -> str' or 'class User(Base)'.
        """
        if isinstance(node, FunctionNode):
            parameters: list[str] = []
            for child in node.children:
                if isinstance(child, VariableNode) and child.kind == "parameter":
                    parameter = f"{child.name}: {child.data_type or 'Any'}"
                    if child.initial_value:
                        parameter += f" = {child.initial_value}"
                    parameters.append(parameter)

            async_prefix = "async " if node.is_async else ""
            name = node.name or "unnamed_function"
            return_type = f" -> {node.return_type}" if node.return_type else ""
            return f"{async_prefix}def {name}({', '.join(parameters)}){return_type}"

        if isinstance(node, TypeDefinitionNode):
            base_types = f"({', '.join(node.base_types)})" if node.base_types else ""
            return f"class {node.name or 'unnamed_class'}{base_types}"

        return f"construct {node.name or 'unnamed'}"

    @staticmethod
    def extract_node_identifier(node: UASTNode) -> list[str]:
        """Extracts the identifiers used in a node and its descendants.

        Identifiers are split into lowercase words, without stopwords and duplicates.

        Args:
            node (UASTNode): Node to extract the identifiers of.

        Returns:
            list[str]: Sorted words, plus the full phrase of each multi-word identifier.
        """
        raw_tokens: set[str] = set()

        def _collect(n: UASTNode) -> None:
            if n.name:
                raw_tokens.add(n.name)
            if isinstance(n, VariableNode) and n.data_type:
                raw_tokens.add(n.data_type)
            if isinstance(n, FunctionNode) and n.return_type:
                raw_tokens.add(n.return_type)
            if isinstance(n, TypeDefinitionNode):
                raw_tokens.update(n.base_types)

            for child in n.children:
                _collect(child)

        _collect(node)

        cleaned_terms: set[str] = set()
        for token in raw_tokens:
            split_token = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", token).replace("_", " ")
            words = [
                word
                for word in split_token.lower().split()
                if len(word) >= 2 and word not in NOISE_STOPWORDS and not word.isdigit()
            ]

            if len(words) > 1:
                cleaned_terms.add(" ".join(words))
            cleaned_terms.update(words)

        return sorted(cleaned_terms)
