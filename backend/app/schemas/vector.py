from pydantic import BaseModel, Field


class VectorSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Natural language search prompt")
    top_k: int = Field(default=5, ge=1, le=50, description="Max search results")
    include_tests: bool = Field(
        default=False,
        description="Whether to include test files and test functions in search results.",
    )


class VectorSearchResult(BaseModel):
    """Compact semantic code search result with raw source code."""

    node_id: str
    name: str
    kind: str
    file_path: str
    start_row: int | None = None
    end_row: int | None = None
    repository_id: int | None = None
    score: float
    raw_code: str = ""
