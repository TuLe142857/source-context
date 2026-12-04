import logging
from pathlib import Path

from app.infra.qdrant import QdrantVectorStore
from app.embedding.utils import EnrichedNodeData, chunk_list

from app.engine.parser.uast import UASTNode
from app.integrations.embedding import BaseEmbedder
from app.embedding.code_enricher import CodeEnricher
from app.embedding.cache import VectorCache

# Setup logger for pipeline execution
logger = logging.getLogger(__name__)


def embedding_uast_batch(
    workspace_id: int,
    branch_id: int,
    candidate_tuples: list[tuple[UASTNode, UASTNode, Path]],
    embedder: BaseEmbedder,
    enricher: CodeEnricher,
    vector_store: QdrantVectorStore,
    batch_size: int = 50,
    max_nodes: int | None = None,
    vector_cache: VectorCache | None = None,
) -> list[list[EnrichedNodeData]]:
    """Enriches UAST nodes, embeds them and upserts the vectors to Qdrant in batches.

    Args:
        workspace_id (int): Target workspace ID.
        branch_id (int): Target branch ID.
        candidate_tuples (list[tuple[UASTNode, UASTNode, Path]]): Tuples of (root_node, target_node, file_path).
        embedder (BaseEmbedder): Client used to embed the text of each node.
        enricher (CodeEnricher): Builds the enriched data of each node, including its summary and embedding text.
        vector_store (QdrantVectorStore): Store the embedded nodes are upserted to.
        batch_size (int, optional): Number of nodes embedded and upserted together. Defaults to 50.
        max_nodes (int | None, optional): Only process the first max_nodes nodes. No limit if None or not positive.
        vector_cache (VectorCache | None, optional): Cache of the document vectors, matching the embedder.
            Only texts missing from it are sent to the embedder. Defaults to None, which disables the cache.

    Returns:
        list[list[EnrichedNodeData]]: Embedded node batches, all stored in Qdrant.

    Raises:
        LLMError: The enricher calls an LLM and the provider call failed.
        EmbeddingError: The embedding provider call failed.
        RuntimeError: Qdrant did not store every node of a batch.
            Whatever the error, batches upserted before it are kept in Qdrant.
    """
    if not candidate_tuples:
        return []

    if max_nodes is not None and max_nodes > 0:
        candidate_tuples = candidate_tuples[:max_nodes]
        logger.info("Limited execution to first %d nodes.", len(candidate_tuples))

    total_nodes = len(candidate_tuples)
    total_batches = (total_nodes + batch_size - 1) // batch_size

    logger.info(
        "Starting Embedding | Embedder: %s/%s (%d dimensions) | Enricher: %s | Total Nodes: %d | Batch Size: %d",
        embedder.provider,
        embedder.model,
        embedder.dimensions,
        enricher.__class__.__name__,
        total_nodes,
        batch_size,
    )

    all_embedded_batches: list[list[EnrichedNodeData]] = []

    for batch_idx, chunk in enumerate(
        chunk_list(candidate_tuples, batch_size), start=1
    ):
        logger.info(
            "--- Batch %d/%d: Enriching & Embedding %d nodes ---",
            batch_idx,
            total_batches,
            len(chunk),
        )

        # 1. Enrich: build the summary and embedding text of each node
        enriched_batch: list[EnrichedNodeData] = []
        for node_idx, (root_node, target_node, file_path) in enumerate(chunk, start=1):
            logger.info(
                "Enriching node [%d/%d] in batch %d: %s (%s)",
                node_idx,
                len(chunk),
                batch_idx,
                target_node.name or "unnamed",
                getattr(target_node, "kind", target_node.node_type),
            )
            enriched_batch.append(
                enricher.enrich_node(
                    source_node=root_node,
                    target_node=target_node,
                    file_path=file_path,
                    workspace_id=workspace_id,
                    branch_id=branch_id,
                )
            )

        # 2. Embed, reusing cached vectors when possible
        embed_texts = [
            item.formatted_embed_text or item.summary or item.signature
            for item in enriched_batch
        ]
        vectors = (
            vector_cache.embed_documents(embedder, embed_texts)
            if vector_cache is not None
            else embedder.embed_documents(embed_texts)
        )
        for item, vector in zip(enriched_batch, vectors, strict=True):
            item.embedding = list(vector)

        # 3. Upsert to Qdrant
        # upsert_batch logs Qdrant errors and returns 0 instead of raising
        upserted_count = vector_store.upsert_batch(
            enriched_batch, vector_size=embedder.dimensions
        )
        if upserted_count != len(enriched_batch):
            raise RuntimeError(
                f"Qdrant stored {upserted_count}/{len(enriched_batch)} nodes "
                f"of batch {batch_idx}/{total_batches}"
            )

        all_embedded_batches.append(enriched_batch)
        logger.info(
            "Batch %d/%d embedded and uploaded to Qdrant.", batch_idx, total_batches
        )

    return all_embedded_batches
