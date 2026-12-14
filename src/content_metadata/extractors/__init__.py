"""Extractors: one module per kind of metadata. See ``base.py`` for the contract."""

from content_metadata.extractors.base import (
    ExtractionContext,
    ExtractionResult,
    Extractor,
    LLMExtractor,
    LocalExtractor,
)
from content_metadata.extractors.registry import available, get, register, resolve

__all__ = [
    "ExtractionContext",
    "ExtractionResult",
    "Extractor",
    "LLMExtractor",
    "LocalExtractor",
    "available",
    "get",
    "register",
    "resolve",
]
