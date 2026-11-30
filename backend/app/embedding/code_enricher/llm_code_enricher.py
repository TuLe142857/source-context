import logging
from pathlib import Path

from .base import CodeEnricher
from app.engine.parser.uast import UASTNode
from app.embedding.utils import EnrichedNodeData
from app.integrations.llm import BaseLLMClient

logger = logging.getLogger(__name__)


class LLMCodeEnricher(CodeEnricher):
    """Enriches nodes with a summary written by an LLM.

    The embedding text is the signature followed by the summary.
    """

    # Same text as the old pipeline, including the missing space after "bullet points."
    SYSTEM_PROMPT = (
        "You are a code intelligence expert. "
        "Analyze the provided code construct and produce a concise, specific 2-3 sentence summary of its exact behavior and operations. "
        "Do NOT use generic filler words, template headings, meta-labels, or bullet points."
        "Clearly describe the purpose and functionality of each function. Avoid generic summaries such as 'Implement {function_name}' under all circumstances."
    )

    def __init__(
            self,
            client: BaseLLMClient,
            max_tokens: int = 600,
            temperature: float = 0.3,
    ) -> None:
        """
        Args:
            client (BaseLLMClient): Client used to generate the summaries.
            max_tokens (int, optional): Maximum number of tokens generated per summary. Defaults to 600.
            temperature (float, optional): Sampling temperature. Defaults to 0.3.
        """
        self.client = client
        self.max_tokens = max_tokens
        self.temperature = temperature

    def enrich_node(
            self,
            source_node: UASTNode,
            target_node: UASTNode,
            file_path: Path | str,
            workspace_id: int,
            branch_id: int
    ) -> EnrichedNodeData:
        """Builds the enriched data of a node. See CodeEnricher.enrich_node.

        Raises:
            LLMError: The LLM provider call failed.
        """
        signature = self.extract_node_signature(target_node)
        source_code = self.extract_source_code(source_node, target_node, file_path)

        summary = self.generate_summary(target_node, signature, source_code)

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
            formatted_embed_text=self.build_embed_text(signature, summary),
        )

    def generate_summary(
            self,
            target_node: UASTNode,
            signature: str,
            source_code: str,
    ) -> str:
        """Asks the LLM to summarize a node.

        Args:
            target_node (UASTNode): Node to summarize.
            signature (str): Signature of the node.
            source_code (str): Source code of the node.

        Returns:
            str: Summary of the node, empty if the LLM returned no text.

        Raises:
            LLMError: The LLM provider call failed.
        """
        summary = self.client.chat(
            message=self.build_user_prompt(target_node, signature, source_code),
            system_prompt=self.SYSTEM_PROMPT,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
        )
        if not summary:
            # Same as the old pipeline: the node is then embedded with its signature only
            logger.warning(
                "%s returned an empty summary for node %s (%s)",
                self.client.model,
                target_node.name or "unnamed",
                target_node.id,
            )
        return summary

    @staticmethod
    def build_user_prompt(
            target_node: UASTNode,
            signature: str,
            source_code: str,
    ) -> str:
        """Builds the user prompt that asks for the summary of a node.

        Args:
            target_node (UASTNode): Node to summarize.
            signature (str): Signature of the node.
            source_code (str): Source code of the node.

        Returns:
            str: User prompt, identical to the one of the old pipeline.
        """
        node_kind = getattr(target_node, "kind", target_node.node_type)
        node_name = target_node.name or "Unnamed"
        docstring = target_node.docstring
        doc_info = f"\n- Docstring: {docstring}" if docstring else ""

        return f"""Summarize the following code construct in 2-3 direct sentences:

Construct Name: {node_name} ({node_kind})
Signature: {signature}
{doc_info}

Source Code:
```
{source_code}
```

STRICT REQUIREMENTS:
1. Explain what this construct specifically does, its key inputs/outputs, and core operations (e.g. database query, authorization check, data transformation).
2. DO NOT use generic phrases like 'implements business logic', 'processes input parameters', 'executes operations', or 'manages response data'.
3. DO NOT include section titles or labels (e.g., 'Core Purpose:', 'Workflow:', '1.', '2.').
4. Output ONLY the plain summary text.
"""

    @staticmethod
    def build_embed_text(signature: str, summary: str) -> str:
        """Builds the embedding text: the signature, a blank line, then the summary.

        Args:
            signature (str): Signature of the node.
            summary (str): Summary of the node.

        Returns:
            str: Text to embed, without labels, docstring or source code.
        """
        return f"{signature}\n\n{summary.strip()}"
