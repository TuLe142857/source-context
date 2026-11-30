from pathlib import Path
import re

from .base import CodeEnricher
from app.engine.parser.uast import TypeDefinitionNode, UASTNode
from app.embedding.utils import EnrichedNodeData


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

    def enrich_node(
            self,
            source_node: UASTNode,
            target_node: UASTNode,
            file_path: Path | str,
            workspace_id: int,
            branch_id: int
    ) -> EnrichedNodeData:
        signature = self.extract_node_signature(target_node)
        source_code = self.extract_source_code(source_node, target_node, file_path)
        scope_name = self.find_enclosing_scope_name(source_node, target_node)

        summary = self.build_summary(
            target_node=target_node,
            signature=signature,
            file_path=file_path,
            scope_name=scope_name,
        )
        formatted_embed_text = self.build_embed_text(
            target_node=target_node,
            signature=signature,
            source_code=source_code,
            file_path=file_path,
            scope_name=scope_name,
            max_code_chars=self.max_code_chars,
        )

        return EnrichedNodeData(
            workspace_id=workspace_id,
            branch_id=branch_id,
            node_id=target_node.id,
            node_type=target_node.node_type,
            kind=getattr(target_node, "kind", target_node.node_type),
            name=target_node.name or "unnamed",
            file_path=str(file_path),
            signature=signature,
            source_code=source_code,
            docstring=target_node.docstring,
            summary=summary,
            identifiers=self.extract_node_identifier(target_node),
            formatted_embed_text=formatted_embed_text,
        )

    @staticmethod
    def build_summary(
            target_node: UASTNode,
            signature: str,
            file_path: Path | str,
            scope_name: str | None,
    ) -> str:
        """Builds a short summary from the docstring or the node metadata.

        Args:
            target_node (UASTNode): Node to summarize.
            signature (str): Signature of the node.
            file_path (Path | str): Path to the source file. Only its name is used.
            scope_name (str | None): Name of the enclosing class, if any.

        Returns:
            str: First docstring line if longer than 10 characters, otherwise a sentence
                with the name and location of the node.
        """
        clean_doc = StaticCodeEnricher.clean_docstring(target_node.docstring)
        if clean_doc:
            first_line = clean_doc.splitlines()[0].strip()
            if len(first_line) > 10:
                return first_line

        file_name = Path(file_path).name
        node_name = target_node.name or "unnamed"

        if isinstance(target_node, TypeDefinitionNode):
            return f"Class `{node_name}` defined in `{file_name}`."

        if scope_name:
            return f"Method `{node_name}` of class `{scope_name}` ({signature}) defined in `{file_name}`."

        return f"Function `{node_name}` ({signature}) defined in `{file_name}`."

    @staticmethod
    def build_embed_text(
            target_node: UASTNode,
            signature: str,
            source_code: str,
            file_path: Path | str,
            scope_name: str | None,
            max_code_chars: int | None,
    ) -> str:
        """Builds the embedding text: file, scope, symbol, keywords, docstring and code.

        Omits empty fields to prevent vector noise.

        Args:
            target_node (UASTNode): Node to build the text of.
            signature (str): Signature of the node.
            source_code (str): Source code of the node.
            file_path (Path | str): Path to the source file.
            scope_name (str | None): Name of the enclosing class, if any.
            max_code_chars (int | None): Maximum number of source code characters to keep. No limit if None.

        Returns:
            str: Multiline text, one labeled field after another.
        """
        keywords = StaticCodeEnricher.split_identifier(target_node.name or "")
        clean_doc = StaticCodeEnricher.clean_docstring(target_node.docstring)

        parts = [
            f"File: {file_path}",
            f"Scope: {scope_name}" if scope_name else None,
            f"Symbol: {target_node.node_type} {signature}",
            f"Keywords: {keywords}" if keywords else None,
            f"Docstring: {clean_doc}" if clean_doc else None,
            # Slicing with None keeps the whole source code
            f"Code:\n{source_code[:max_code_chars]}" if source_code else None,
        ]
        return "\n".join(part for part in parts if part)

    @staticmethod
    def find_enclosing_scope_name(
            source_node: UASTNode,
            target_node: UASTNode,
    ) -> str | None:
        """Finds the name of the class or type definition that encloses a node.

        Args:
            source_node (UASTNode): Root node of the file that contains the target node.
            target_node (UASTNode): Node to locate.

        Returns:
            str | None: Name of the closest enclosing type, or None if there is none.
        """
        scope_name: str | None = None

        def _traverse(node: UASTNode, current_scope: str | None) -> bool:
            nonlocal scope_name
            if node.id == target_node.id:
                scope_name = current_scope
                return True

            if isinstance(node, TypeDefinitionNode) and node.name:
                current_scope = node.name

            for child in node.children:
                if _traverse(child, current_scope):
                    return True
            return False

        _traverse(source_node, None)
        return scope_name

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
