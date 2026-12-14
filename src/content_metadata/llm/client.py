from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from content_metadata import progress
from content_metadata.config import Settings

log = logging.getLogger(__name__)

Message = dict[str, Any]
_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


class LLMError(RuntimeError):
    pass


@dataclass(frozen=True)
class Usage:
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cost_usd: float | None = None


@dataclass(frozen=True)
class LLMResponse[T: BaseModel]:
    output: T
    model: str
    usage: Usage


class LLMClient(Protocol):
    async def structured[T: BaseModel](
        self, messages: list[Message], response_model: type[T]
    ) -> LLMResponse[T]: ...


class LiteLLMClient:
    """Structured-output calls through LiteLLM (Gemini by default)."""

    def __init__(self, settings: Settings) -> None:
        import litellm

        litellm.suppress_debug_info = True
        self._s = settings
        self._sem = asyncio.Semaphore(settings.llm_max_concurrency)

    async def structured[T: BaseModel](
        self, messages: list[Message], response_model: type[T]
    ) -> LLMResponse[T]:
        import litellm

        kwargs: dict[str, Any] = {
            "model": self._s.llm_model,
            "messages": messages,
            "response_format": response_model,
            "timeout": self._s.llm_timeout_s,
            "num_retries": self._s.llm_num_retries,
        }
        if self._s.llm_reasoning_effort:
            kwargs["reasoning_effort"] = self._s.llm_reasoning_effort
        if self._s.gemini_api_key and self._s.llm_model.startswith("gemini/"):
            kwargs["api_key"] = self._s.gemini_api_key.get_secret_value()

        task = progress.current()
        if self._sem.locked():
            task.update(detail="queued (LLM concurrency limit)")
        async with self._sem:
            task.reset(total=None, detail=f"waiting for {self._s.llm_model}")
            resp: Any = await litellm.acompletion(**kwargs)

        content = resp.choices[0].message.content
        if not content:
            reason = resp.choices[0].finish_reason
            raise LLMError(f"Empty response from {self._s.llm_model} (finish_reason={reason})")
        try:
            output = response_model.model_validate_json(_FENCE_RE.sub("", content).strip())
        except ValidationError as exc:
            raise LLMError(f"Response did not match {response_model.__name__}: {exc}") from exc

        return LLMResponse(output=output, model=resp.model or self._s.llm_model, usage=_usage(resp))


def _usage(resp: Any) -> Usage:
    import litellm

    u = getattr(resp, "usage", None)
    try:
        cost: float | None = litellm.completion_cost(completion_response=resp)
    except Exception:  # unknown pricing for new models is not an error
        cost = None
    return Usage(
        prompt_tokens=getattr(u, "prompt_tokens", None),
        completion_tokens=getattr(u, "completion_tokens", None),
        cost_usd=cost,
    )
