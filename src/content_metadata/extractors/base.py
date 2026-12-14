"""The extractor contract.

An extractor turns a ``Content`` (plus outputs of the extractors it ``requires``) into a
Pydantic ``output_model`` and knows how to flatten that output into ``TableRow``s.

- ``LocalExtractor``: CPU work run in a thread (Whisper, PySceneDetect, ...)
- ``LLMExtractor``: prompt file + response schema -> LiteLLM structured output
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from importlib import resources
from string import Template
from typing import Any, ClassVar

from pydantic import BaseModel

from content_metadata import progress
from content_metadata.config import Settings
from content_metadata.domain import Content
from content_metadata.llm import LLMClient, Usage
from content_metadata.llm.client import Message
from content_metadata.storage.tables import TableRow


@dataclass
class ExtractionContext:
    content: Content
    settings: Settings
    llm: LLMClient
    results: dict[str, BaseModel] = field(default_factory=dict)

    def get[T: BaseModel](self, name: str, type_: type[T]) -> T:
        value = self.results[name]
        if not isinstance(value, type_):
            raise TypeError(f"Result {name!r} is {type(value).__name__}, not {type_.__name__}")
        return value

    def maybe[T: BaseModel](self, name: str, type_: type[T]) -> T | None:
        return self.get(name, type_) if name in self.results else None


@dataclass
class ExtractionResult[T: BaseModel]:
    output: T
    model: str | None = None
    usage: Usage | None = None


class Extractor[OutT: BaseModel](ABC):
    name: ClassVar[str]
    version: ClassVar[str]  # bump whenever prompt, schema or algorithm changes
    description: ClassVar[str] = ""
    output_model: ClassVar[type[BaseModel]]
    tables: ClassVar[tuple[type[TableRow], ...]] = ()
    requires: ClassVar[tuple[str, ...]] = ()  # must succeed, else this is skipped
    uses: ClassVar[tuple[str, ...]] = ()  # run first if possible, but optional

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def is_applicable(self, content: Content) -> bool:
        return True

    def fingerprint(self) -> dict[str, Any]:
        """Settings that change the output. Part of the cache key."""
        return {}

    def cache_key(self) -> str:
        payload = json.dumps(
            {"version": self.version, **self.fingerprint()}, sort_keys=True, default=str
        )
        return hashlib.sha256(payload.encode()).hexdigest()[:16]

    @abstractmethod
    async def extract(self, ctx: ExtractionContext) -> ExtractionResult[OutT]: ...

    @abstractmethod
    def to_rows(self, output: OutT, content_id: str, run_id: str) -> list[TableRow]: ...


class LocalExtractor[OutT: BaseModel](Extractor[OutT]):
    async def extract(self, ctx: ExtractionContext) -> ExtractionResult[OutT]:
        return await asyncio.to_thread(self.run_sync, ctx)

    @abstractmethod
    def run_sync(self, ctx: ExtractionContext) -> ExtractionResult[OutT]: ...


class LLMExtractor[RespT: BaseModel, OutT: BaseModel](Extractor[OutT]):
    """Renders ``prompts/<prompt_file>`` with ``prompt_vars`` and asks for ``response_model``."""

    response_model: ClassVar[type[BaseModel]]
    prompt_file: ClassVar[str]

    def fingerprint(self) -> dict[str, Any]:
        return {
            "llm_model": self.settings.llm_model,
            "reasoning_effort": self.settings.llm_reasoning_effort,
            "prompt": hashlib.sha256(load_prompt(self.prompt_file).encode()).hexdigest()[:12],
        }

    @abstractmethod
    def prompt_vars(self, ctx: ExtractionContext) -> dict[str, str]: ...

    def build_messages(self, ctx: ExtractionContext) -> list[Message]:
        user = Template(load_prompt(self.prompt_file)).substitute(self.prompt_vars(ctx))
        return [
            {"role": "system", "content": load_prompt("system.md")},
            {"role": "user", "content": user},
        ]

    @abstractmethod
    def postprocess(self, response: RespT, ctx: ExtractionContext) -> OutT: ...

    async def extract(self, ctx: ExtractionContext) -> ExtractionResult[OutT]:
        # Message building may do blocking work (e.g. decoding keyframes): keep it off the loop.
        progress.current().update(detail="building prompt")
        messages = await asyncio.to_thread(self.build_messages, ctx)
        # Back to an indeterminate spinner: there is no meaningful progress while the model works.
        progress.current().reset(total=None, detail="waiting for model")
        resp = await ctx.llm.structured(messages, self.response_model)
        output = self.postprocess(resp.output, ctx)  # type: ignore[arg-type]
        return ExtractionResult(output=output, model=resp.model, usage=resp.usage)


def load_prompt(name: str) -> str:
    return (
        resources.files("content_metadata.extractors")
        .joinpath("prompts", name)
        .read_text(encoding="utf-8")
    )
