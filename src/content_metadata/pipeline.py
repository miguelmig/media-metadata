"""Orchestration: fetch -> probe -> run the extractor DAG -> persist. No metadata logic here."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel

from content_metadata import extractors as registry
from content_metadata import progress
from content_metadata.cache import ResultCache
from content_metadata.config import Settings
from content_metadata.domain import Content
from content_metadata.extractors.base import ExtractionContext, Extractor
from content_metadata.llm import LiteLLMClient, LLMClient
from content_metadata.media.probe import probe, sha256_file
from content_metadata.sources import Fetcher, fetch
from content_metadata.storage import ContentRow, Repository, RunRow

log = logging.getLogger(__name__)

Status = Literal["ok", "cached", "skipped", "failed"]


@dataclass
class ExtractorReport:
    name: str
    status: Status
    run_id: str | None = None
    elapsed_s: float = 0.0
    detail: str | None = None
    rows: int = 0


@dataclass
class PipelineReport:
    content: Content
    extractors: list[ExtractorReport] = field(default_factory=list)
    results: dict[str, BaseModel] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return all(r.status != "failed" for r in self.extractors)


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        repo: Repository,
        *,
        llm: LLMClient | None = None,
        fetchers: Sequence[Fetcher] | None = None,
        force: bool = False,
    ) -> None:
        self.settings = settings
        self.repo = repo
        self.llm = llm or LiteLLMClient(settings)
        self.fetchers = fetchers
        self.force = force
        self.cache = ResultCache(settings.results_dir)

    async def load(self, uri: str) -> Content:
        with progress.task("fetch", detail=uri):
            fetched = await asyncio.to_thread(fetch, uri, self.settings, self.fetchers)
        with progress.task("hash", total=fetched.path.stat().st_size, unit="bytes") as hashing:
            media, content_id = await asyncio.gather(
                asyncio.to_thread(probe, fetched.path),
                asyncio.to_thread(
                    sha256_file, fetched.path, on_bytes=lambda n: hashing.update(advance=n)
                ),
            )
        content = Content(
            content_id=content_id,
            source_uri=fetched.source_uri,
            path=fetched.path,
            media=media,
            source=fetched.source,
        )
        self.repo.upsert_content(ContentRow.from_content(content, datetime.now(UTC)))
        return content

    async def run(self, uri: str, extractor_names: Sequence[str] | None = None) -> PipelineReport:
        order = registry.resolve(extractor_names)  # fail fast on unknown names, before downloading
        content = await self.load(uri)
        log.info("Content %s (%s)", content.content_id[:12], content.source.title or uri)

        ctx = ExtractionContext(content=content, settings=self.settings, llm=self.llm)
        instances = {name: registry.get(name)(self.settings) for name in order}
        tasks: dict[str, asyncio.Task[ExtractorReport]] = {}

        async def run_one(ext: Extractor) -> ExtractorReport:
            for dep in ext.requires:
                dep_report = await tasks[dep]
                if dep_report.status not in ("ok", "cached"):
                    return ExtractorReport(ext.name, "skipped", detail=f"{dep} {dep_report.status}")
            for dep in ext.uses:
                await tasks[dep]
            if not ext.is_applicable(content):
                return ExtractorReport(ext.name, "skipped", detail="not applicable to this media")
            return await self._execute(ext, ctx)

        with progress.task(
            "extractors", total=len(order), detail=content.source.title or uri
        ) as overall:

            async def run_and_count(ext: Extractor) -> ExtractorReport:
                report = await run_one(ext)
                overall.update(advance=1)
                return report

            # `order` is topological, so every dependency's task exists before it is awaited.
            for name in order:
                tasks[name] = asyncio.create_task(run_and_count(instances[name]), name=name)
            reports = list(await asyncio.gather(*tasks.values()))
        return PipelineReport(content=content, extractors=reports, results=dict(ctx.results))

    async def _execute(self, ext: Extractor, ctx: ExtractionContext) -> ExtractorReport:
        content_id = ctx.content.content_id
        key = ext.cache_key()
        t0 = time.perf_counter()

        if not self.force and (hit := self.cache.get(content_id, ext.name, key, ext.output_model)):
            ctx.results[ext.name] = hit.output
            rows = 0
            if not self.repo.has_run(hit.run.run_id):  # e.g. CSVs were deleted: re-materialize
                data_rows = ext.to_rows(hit.output, content_id, hit.run.run_id)
                self.repo.save_run(hit.run, data_rows)
                rows = len(data_rows)
            return ExtractorReport(
                ext.name, "cached", hit.run.run_id, time.perf_counter() - t0, rows=rows
            )

        run_id = str(uuid.uuid4())
        started = datetime.now(UTC)
        log.debug("Running %s", ext.name)
        try:
            with progress.task(ext.name):
                result = await ext.extract(ctx)
            data_rows = ext.to_rows(result.output, content_id, run_id)
        except Exception as exc:
            error = _compact_error(exc)
            log.error("Extractor %s failed: %s", ext.name, error[:500])
            log.debug("Traceback for %s", ext.name, exc_info=True)
            self.repo.save_run(
                RunRow(
                    run_id=run_id,
                    content_id=content_id,
                    extractor=ext.name,
                    extractor_version=ext.version,
                    cache_key=key,
                    status="failed",
                    started_at=started,
                    finished_at=datetime.now(UTC),
                    error=error[:2000],
                ),
                [],
            )
            return ExtractorReport(
                ext.name,
                "failed",
                run_id,
                time.perf_counter() - t0,
                detail=error[:200],
            )

        usage = result.usage
        run = RunRow(
            run_id=run_id,
            content_id=content_id,
            extractor=ext.name,
            extractor_version=ext.version,
            cache_key=key,
            status="ok",
            model=result.model,
            prompt_tokens=usage.prompt_tokens if usage else None,
            completion_tokens=usage.completion_tokens if usage else None,
            cost_usd=usage.cost_usd if usage else None,
            started_at=started,
            finished_at=datetime.now(UTC),
        )
        self.repo.save_run(run, data_rows)
        self.cache.put(run, result.output)
        ctx.results[ext.name] = result.output
        return ExtractorReport(
            ext.name, "ok", run_id, time.perf_counter() - t0, rows=len(data_rows)
        )


def _compact_error(exc: BaseException) -> str:
    """One line: provider errors often embed multi-line JSON bodies."""
    return " ".join(f"{type(exc).__name__}: {exc}".split())
