"""Enrichment contract for candidates read from the code graph."""

from abc import ABC, abstractmethod

from app.embedding.utils import EnrichedNodeData


class CodeEnricher(ABC):
    """Prepare the summary and embedding text for one stored definition."""

    @abstractmethod
    def enrich_node(self, item: EnrichedNodeData) -> None:
        """Populate the summary and formatted text in place."""
