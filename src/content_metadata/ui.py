"""Terminal presentation for the CLI: a rich progress reporter and result tables."""

from __future__ import annotations

from typing import Any

from rich import box, filesize
from rich.console import Console
from rich.markup import escape
from rich.progress import (
    BarColumn,
    Progress,
    ProgressColumn,
    SpinnerColumn,
    TaskID,
    TaskProgressColumn,
    TextColumn,
)
from rich.progress import Task as RichProgressTask
from rich.table import Column, Table
from rich.text import Text

from content_metadata.pipeline import PipelineReport
from content_metadata.progress import Unit

console = Console(highlight=False)

_STATUS = {
    "ok": ("✓", "green"),
    "cached": ("●", "cyan"),
    "skipped": ("-", "yellow"),
    "failed": ("✗", "red"),
}
_LABEL_WIDTH = 12


def _clock(seconds: float) -> str:
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class _AmountColumn(ProgressColumn):
    """``done/total`` in the task's unit; just ``done`` while the total is unknown."""

    def render(self, task: RichProgressTask) -> Text:
        unit: Unit = task.fields.get("unit", "items")
        done, total = task.completed, task.total
        if unit == "items" and not total:
            return Text("")
        if unit == "bytes":
            if total:
                base, suffix = filesize.pick_unit_and_suffix(
                    int(total), ["B", "kB", "MB", "GB", "TB"], 1000
                )
                text = f"{done / base:.1f}/{total / base:.1f} {suffix}"
            else:
                text = filesize.decimal(int(done))
        elif unit == "seconds":
            text = f"{_clock(done)}/{_clock(total)}" if total else _clock(done)
        else:
            text = f"{int(done):,}/{int(total):,}" if total else f"{int(done):,}"
            text += " frames" if unit == "frames" else ""
        return Text(text, style="progress.download")


class _TimeColumn(ProgressColumn):
    """Elapsed time, plus the estimate to completion when there is a total to estimate from."""

    def render(self, task: RichProgressTask) -> Text:
        elapsed = task.finished_time if task.finished else task.elapsed
        text = Text(_clock(elapsed or 0), style="progress.elapsed")
        remaining = task.time_remaining
        if task.total and not task.finished and remaining is not None:
            text.append(f" ~{_clock(remaining)} left", style="progress.remaining")
        return text


def _description(label: str, detail: str) -> str:
    text = f"[bold]{escape(label):<{_LABEL_WIDTH}}[/]"
    return f"{text} [dim]{escape(detail)}[/]" if detail else text


class _RichTask:
    def __init__(self, progress: Progress, task_id: TaskID, label: str, detail: str) -> None:
        self._progress = progress
        self._id = task_id
        self._label = label
        self._detail = detail

    def update(
        self,
        *,
        completed: float | None = None,
        total: float | None = None,
        advance: float | None = None,
        detail: str | None = None,
        unit: Unit | None = None,
    ) -> None:
        kwargs: dict[str, Any] = {}
        if detail is not None and detail != self._detail:
            self._detail = detail
            kwargs["description"] = _description(self._label, detail)
        if unit is not None:
            kwargs["unit"] = unit
        self._progress.update(self._id, completed=completed, total=total, advance=advance, **kwargs)

    def reset(self, *, total: float | None = None, detail: str | None = None) -> None:
        if detail is not None:
            self._detail = detail
        self._progress.reset(
            self._id, total=total, description=_description(self._label, self._detail)
        )
        if total is None:  # rich's reset keeps the old total; the previous one no longer applies
            for t in self._progress.tasks:
                if t.id == self._id:
                    t.total = None

    def close(self) -> None:
        self._progress.remove_task(self._id)


class RichReporter:
    """Live progress lines on ``console``; log records and tables print above them."""

    def __init__(self) -> None:
        self.progress = Progress(
            SpinnerColumn(finished_text=" "),
            TextColumn(
                "{task.description}",
                table_column=Column(no_wrap=True, overflow="ellipsis", max_width=64),
            ),
            BarColumn(bar_width=28),
            TaskProgressColumn(),
            _AmountColumn(),
            _TimeColumn(),
            console=console,
            transient=True,
        )

    def __enter__(self) -> RichReporter:
        self.progress.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.progress.stop()

    def add(self, label: str, *, total: float | None, unit: Unit, detail: str) -> _RichTask:
        task_id = self.progress.add_task(_description(label, detail), total=total, unit=unit)
        return _RichTask(self.progress, task_id, label, detail)


def report_table(report: PipelineReport) -> Table:
    c = report.content
    title = Text.assemble(
        (c.source.title or c.source_uri, "bold"), "  ", (c.content_id[:12], "dim")
    )
    table = Table(title=title, title_justify="left", box=box.ROUNDED, header_style="bold dim")
    table.add_column("extractor")
    table.add_column("status")
    table.add_column("rows", justify="right")
    table.add_column("time", justify="right")
    table.add_column("detail", overflow="fold", style="dim")
    for r in report.extractors:
        icon, style = _STATUS[r.status]
        table.add_row(
            r.name,
            Text(f"{icon} {r.status}", style=style),
            Text(f"{r.rows:,}", style="" if r.rows else "dim"),
            f"{r.elapsed_s:.1f}s",
            r.detail or "",
        )
    counts = {s: sum(r.status == s for r in report.extractors) for s in _STATUS}
    table.caption = Text("  ").join(
        Text(f"{n} {s}", style=_STATUS[s][1]) for s, n in counts.items() if n
    )
    table.caption_justify = "left"
    return table
