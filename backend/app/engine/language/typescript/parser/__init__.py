"""TypeScript and TSX parsers: one grammar and UAST converter each."""

from functools import lru_cache

from app.engine.parser.uast import BaseUASTConverter, UASTConverter

from .adapter import (
    get_tsx_adapter,
    get_tsx_language,
    get_typescript_adapter,
    get_typescript_language,
)


@lru_cache
def get_typescript_converter() -> UASTConverter:
    """Return the converter for plain TypeScript."""

    return BaseUASTConverter(
        get_typescript_adapter(),
    )


@lru_cache
def get_tsx_converter() -> UASTConverter:
    """Return the converter for TSX."""

    return BaseUASTConverter(
        get_tsx_adapter(),
    )


__all__ = [
    "get_tsx_converter",
    "get_tsx_language",
    "get_typescript_converter",
    "get_typescript_language",
]
