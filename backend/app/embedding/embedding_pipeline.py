"""Enrich, embed and persist bounded batches of code definitions."""

from collections.abc import Iterable

from neomodel import db

from app.embedding.cache import VectorCache
from app.embedding.code_enricher import CodeEnricher
from app.embedding.utils import EnrichedNodeData
from app.engine.graph.model import ProjectNodeModel
from app.infra.qdrant import QdrantVectorStore
from app.integrations.embedding import BaseEmbedder


def _store_batch(
    batch: list[EnrichedNodeData],
    embedder: BaseEmbedder,
    vector_store: QdrantVectorStore,
    vector_cache: VectorCache | None,
    root: ProjectNodeModel,
) -> None:
    texts = [item.formatted_embed_text or item.summary or item.signature for item in batch]
    vectors = (
        vector_cache.embed_documents(embedder, texts) if vector_cache is not None else embedder.embed_documents(texts)
    )
    try:
        for item, vector in zip(batch, vectors, strict=True):
            item.embedding = list(vector)
        # UUIDv5 point IDs are stable per node. Validate every owner before upsert,
        # including nodes without summaries, to prevent overwriting active vectors.
        rows, _ = db.cypher_query(
            """
            UNWIND $batch AS item
            MATCH (n:Node {uid: item.uid})
            MATCH (p:Project {uid: $root_uid, status: 'BUILDING', indexing_job_id: $job})
                  -[:INCLUDES]->(:File {uid: n.file_node_uid})
            WHERE p.uid < 0
            SET n.summary = coalesce(item.summary, n.summary)
            RETURN count(n)
            """,
            {
                "batch": [{"uid": item.node_id, "summary": item.summary} for item in batch],
                "root_uid": root.uid,
                "job": root.indexing_job_id,
            },
        )
        if rows != [[len(batch)]]:
            raise RuntimeError(f"Invalid embedding ownership for graph {root.uid}")
        stored = vector_store.upsert_batch(batch, root=root, vector_size=embedder.dimensions)
    finally:
        for item in batch:
            item.embedding = None
    if stored != len(batch):
        raise RuntimeError(f"Qdrant stored {stored}/{len(batch)} nodes of batch")


def embed_candidates(
    candidates: Iterable[EnrichedNodeData],
    embedder: BaseEmbedder,
    enricher: CodeEnricher,
    vector_store: QdrantVectorStore,
    vector_cache: VectorCache | None,
    root: ProjectNodeModel,
    batch_size: int = 50,
    max_bytes: int = 2 * 1024 * 1024,
) -> int:
    """Store one batch at a time, counting UTF-8 bytes before embedding.

    A single oversized definition is sent alone to preserve its full text.
    """
    if batch_size <= 0 or max_bytes <= 0:
        raise ValueError("Batch limits must be positive")
    batch: list[EnrichedNodeData] = []
    total = 0
    size = 0
    for item in candidates:
        enricher.enrich_node(item)
        item.name = item.name or "unnamed"
        item.source_code = ""  # Consumed by the enricher, absent from the Qdrant payload.
        item_size = sum(
            len(text.encode())
            for text in (
                item.node_id,
                item.node_type,
                item.kind,
                item.name,
                item.file_path,
                item.signature,
                item.docstring,
                item.summary,
                item.formatted_embed_text,
                *item.identifiers,
            )
            if text
        )
        if batch and size + item_size > max_bytes:
            _store_batch(batch, embedder, vector_store, vector_cache, root)
            batch = []
            size = 0
        batch.append(item)
        size += item_size
        total += 1
        if len(batch) >= batch_size or size >= max_bytes:
            _store_batch(batch, embedder, vector_store, vector_cache, root)
            batch = []
            size = 0
    if batch:
        _store_batch(batch, embedder, vector_store, vector_cache, root)
    return total
