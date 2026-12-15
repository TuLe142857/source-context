import hashlib
import logging
from datetime import timedelta
from pathlib import Path

from redis import Redis, RedisError

from app.embedding.utils import EnrichedNodeData
from app.engine.parser.uast import UASTNode
from app.integrations.llm import BaseLLMClient

from .base import CodeEnricher

logger = logging.getLogger(__name__)


class LLMCodeEnricher(CodeEnricher):
    """Enriches nodes with a summary written by an LLM.

    The embedding text is the signature followed by the summary.
    """

    # Same text as the old pipeline, including the missing space after "bullet points."
    SYSTEM_PROMPT = (
        "You are a code intelligence expert. "
        "Analyze the provided code construct and produce a concise, specific 2-3 sentence "
        "summary of its exact behavior and operations. "
        "Do NOT use generic filler words, template headings, meta-labels, or bullet points."
        "Clearly describe the purpose and functionality of each function. Avoid generic "
        "summaries such as 'Implement {function_name}' under all circumstances."
    )

    USER_PROMPT_TEMPLATE = """Summarize the following code construct in 2-3 direct sentences:

Construct Name: {node_name} ({node_kind})
Signature: {signature}
{doc_info}

Source Code:
```
{source_code}
```

STRICT REQUIREMENTS:
1. Explain what this construct specifically does, its key inputs/outputs, and core operations \
(e.g. database query, authorization check, data transformation).
2. DO NOT use generic phrases like 'implements business logic', 'processes input parameters', \
'executes operations', or 'manages response data'.
3. DO NOT include section titles or labels (e.g., 'Core Purpose:', 'Workflow:', '1.', '2.').
4. Output ONLY the plain summary text.
"""

    CACHE_TTL = timedelta(days=30)
    """How long a cached summary lives; refreshed on each cache hit."""

    def __init__(
        self,
        client: BaseLLMClient,
        max_tokens: int = 600,
        temperature: float = 0.3,
        redis_cache_url: str | None = None,
    ) -> None:
        """
        Args:
            client (BaseLLMClient): Client used to generate the summaries.
            max_tokens (int, optional): Maximum number of tokens generated per summary. Defaults to 600.
            temperature (float, optional): Sampling temperature. Defaults to 0.3.
            redis_cache_url (str, optional): Redis URL used to cache the summaries.
                Defaults to None, which disables the cache.
        """
        self.client = client
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.redis: Redis | None = (
            Redis.from_url(redis_cache_url, decode_responses=True)
            if redis_cache_url is not None
            else None
        )

    def enrich_node(
        self,
        source_node: UASTNode,
        target_node: UASTNode,
        file_path: Path | str,
        workspace_id: int,
        repo_id: int,
    ) -> EnrichedNodeData:
        """Builds the enriched data of a node. See CodeEnricher.enrich_node.

        Raises:
            LLMError: The LLM provider call failed.
        """
        signature = self.extract_node_signature(target_node)
        source_code = self.extract_source_code(source_node, target_node, file_path)
        user_prompt = self.build_user_prompt(target_node, signature, source_code)
        summary = self.get_summary(target_node, user_prompt)

        return EnrichedNodeData(
            workspace_id=workspace_id,
            repo_id=repo_id,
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

    def get_summary(self, target_node: UASTNode, user_prompt: str) -> str:
        """Returns the summary of a node, from the Redis cache when possible.

        The cache is best-effort: a Redis error is logged and the LLM is called
        instead. Empty summaries are not cached.

        Args:
            target_node (UASTNode): Node to summarize.
            user_prompt (str): User prompt built by build_user_prompt.

        Returns:
            str: Summary of the node, empty if the LLM returned no text.

        Raises:
            LLMError: The LLM provider call failed.
        """
        if self.redis is None:
            return self.generate_summary(target_node, user_prompt)

        cache_key = self.build_cache_key(user_prompt)
        try:
            cached = self.redis.getex(cache_key, ex=self.CACHE_TTL)
            if cached is not None:
                return cached
        except RedisError:
            logger.warning("Redis cache read failed for %s", cache_key, exc_info=True)

        summary = self.generate_summary(target_node, user_prompt)
        if summary:
            try:
                self.redis.set(cache_key, summary, ex=self.CACHE_TTL)
            except RedisError:
                logger.warning(
                    "Redis cache write failed for %s", cache_key, exc_info=True
                )
        return summary

    def build_cache_key(self, user_prompt: str) -> str:
        """Builds the Redis key of a summary from the model and both prompts.

        Args:
            user_prompt (str): User prompt built by build_user_prompt.

        Returns:
            str: Cache key, changed by any change of model or prompt.
        """
        digest = hashlib.sha256(
            f"{self.SYSTEM_PROMPT}\0{user_prompt}".encode()
        ).hexdigest()
        return f"llm_summary:{self.client.model}:{digest}"

    def generate_summary(self, target_node: UASTNode, user_prompt: str) -> str:
        """Asks the LLM to summarize a node.

        Args:
            target_node (UASTNode): Node to summarize, used for logging.
            user_prompt (str): User prompt built by build_user_prompt.

        Returns:
            str: Summary of the node, empty if the LLM returned no text.

        Raises:
            LLMError: The LLM provider call failed.
        """
        summary = self.client.chat(
            message=user_prompt,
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

    @classmethod
    def build_user_prompt(
        cls,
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
        docstring = target_node.docstring
        return cls.USER_PROMPT_TEMPLATE.format(
            node_name=target_node.name or "Unnamed",
            node_kind=getattr(target_node, "kind", target_node.node_type),
            signature=signature,
            doc_info=f"\n- Docstring: {docstring}" if docstring else "",
            source_code=source_code,
        )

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
