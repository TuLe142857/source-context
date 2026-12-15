import hashlib
import logging
import struct
from collections.abc import Sequence
from typing import cast

from app.integrations.embedding import BaseEmbedder

from .store import CacheStore

logger = logging.getLogger(__name__)


class VectorCache:
    """Caches the document vectors of one embedding model and dimension.

    Keys are ``embedding:{model}:{dimensions}:{sha256 of the text}``. Vectors are
    stored as little-endian float32, the precision Qdrant stores them with.
    Only document vectors belong here: some providers embed a query differently
    from a document with the same text.
    """

    def __init__(self, store: CacheStore, model: str, dimensions: int) -> None:
        """
        Args:
            store (CacheStore): Store holding the packed vectors.
            model (str): Embedding model the vectors come from.
            dimensions (int): Dimensions of the vectors.
        """
        if dimensions <= 0:
            raise ValueError("dimensions must be greater than zero")
        self.store = store
        self.model = model
        self.dimensions = dimensions
        self._format = f"<{dimensions}f"

    def build_key(self, text: str) -> str:
        """Builds the cache key of the vector of a text.

        Args:
            text (str): Text to embed.

        Returns:
            str: Cache key ``embedding:{model}:{dimensions}:{sha256 of text}``.
        """
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return f"embedding:{self.model}:{self.dimensions}:{digest}"

    def get_many(self, texts: Sequence[str]) -> list[list[float] | None]:
        """Returns the cached vector of each text, None when not cached.

        A cached value of the wrong size is treated as not cached.
        """
        raw_values = self.store.get_many([self.build_key(text) for text in texts])
        return [self._unpack(raw) for raw in raw_values]

    def set_many(
        self, texts: Sequence[str], vectors: Sequence[Sequence[float]]
    ) -> None:
        """Caches the vector of each text.

        Raises:
            ValueError: A vector does not have `dimensions` values, or the
                numbers of texts and vectors differ.
        """
        items: dict[str, bytes] = {}
        for text, vector in zip(texts, vectors, strict=True):
            if len(vector) != self.dimensions:
                raise ValueError(
                    f"expected a {self.dimensions}-dimensional vector, got {len(vector)}"
                )
            items[self.build_key(text)] = struct.pack(self._format, *vector)
        self.store.set_many(items)

    def embed_documents(
        self, embedder: BaseEmbedder, texts: Sequence[str]
    ) -> list[list[float]]:
        """Embeds documents, sending only the texts missing from the cache.

        Each distinct missing text is embedded once, then cached.

        Args:
            embedder (BaseEmbedder): Embedder of the same model and dimensions as this cache.
            texts (Sequence[str]): Texts to embed.

        Returns:
            list[list[float]]: Vector of each text, in the order of `texts`.

        Raises:
            ValueError: The embedder does not match the model or dimensions of the cache.
            EmbeddingError: The embedding provider call failed.
        """
        if (embedder.model, embedder.dimensions) != (self.model, self.dimensions):
            raise ValueError(
                f"embedder {embedder.model}/{embedder.dimensions} does not match "
                f"vector cache {self.model}/{self.dimensions}"
            )

        vectors = self.get_many(texts)

        # Indexes of each distinct text missing from the cache, in first-seen order
        missing: dict[str, list[int]] = {}
        for index, (text, vector) in enumerate(zip(texts, vectors, strict=True)):
            if vector is None:
                missing.setdefault(text, []).append(index)

        logger.info(
            "Vector cache: %d/%d texts cached, %d distinct texts to embed",
            len(texts) - sum(len(indexes) for indexes in missing.values()),
            len(texts),
            len(missing),
        )

        if missing:
            missing_texts = list(missing)
            new_vectors = [
                list(vector) for vector in embedder.embed_documents(missing_texts)
            ]
            self.set_many(missing_texts, new_vectors)
            for text, vector in zip(missing_texts, new_vectors, strict=True):
                for index in missing[text]:
                    vectors[index] = vector

        # Every text now has a vector, from the cache or the embedder
        return cast(list[list[float]], vectors)

    def _unpack(self, raw: bytes | None) -> list[float] | None:
        """Unpacks a cached vector, None if missing or not of the expected size."""
        if raw is None or len(raw) != 4 * self.dimensions:
            return None
        return list(struct.unpack(self._format, raw))
