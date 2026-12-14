"""Progress reporting that library code can use without knowing who (if anyone) is watching.

Code doing long work opens a task with ``progress.task(...)`` and updates it, or updates the
task it is running under via ``progress.current()``. Both are no-ops unless a reporter was
installed with ``progress.use(...)`` (the CLI installs a rich one). The current reporter and
task live in context variables, so they follow ``asyncio`` tasks and ``asyncio.to_thread``.

Only report a ``total`` when it is real (bytes, audio seconds, frames, counts); otherwise leave
it ``None`` and the task shows as indeterminate.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal, Protocol

Unit = Literal["bytes", "seconds", "frames", "items"]


class Task(Protocol):
    def update(
        self,
        *,
        completed: float | None = None,
        total: float | None = None,
        advance: float | None = None,
        detail: str | None = None,
        unit: Unit | None = None,
    ) -> None:
        """Change progress. ``total=None`` leaves it as is: use ``reset`` to drop it."""
        ...

    def reset(self, *, total: float | None = None, detail: str | None = None) -> None:
        """Start over at zero (and restart the clock), e.g. for the next file of a download.

        ``total=None`` makes the task indeterminate until a total is given again.
        """
        ...

    def close(self) -> None: ...


class Reporter(Protocol):
    def add(self, label: str, *, total: float | None, unit: Unit, detail: str) -> Task: ...


class _NullTask:
    def update(self, **_: object) -> None:
        pass

    def reset(self, **_: object) -> None:
        pass

    def close(self) -> None:
        pass


class _NullReporter:
    def add(self, label: str, *, total: float | None, unit: Unit, detail: str) -> Task:
        return _NullTask()


_NULL_TASK = _NullTask()
_NULL_REPORTER = _NullReporter()
_reporter: ContextVar[Reporter | None] = ContextVar("progress_reporter", default=None)
_current: ContextVar[Task | None] = ContextVar("progress_task", default=None)


@contextmanager
def use(reporter: Reporter) -> Iterator[Reporter]:
    """Send progress opened in this context (and tasks/threads started from it) to ``reporter``."""
    token = _reporter.set(reporter)
    try:
        yield reporter
    finally:
        _reporter.reset(token)


@contextmanager
def task(
    label: str, *, total: float | None = None, unit: Unit = "items", detail: str = ""
) -> Iterator[Task]:
    """A progress line for the duration of the block; it becomes ``current()`` inside it."""
    t = (_reporter.get() or _NULL_REPORTER).add(label, total=total, unit=unit, detail=detail)
    token = _current.set(t)
    try:
        yield t
    finally:
        _current.reset(token)
        t.close()


def current() -> Task:
    """The innermost open task, or a no-op one."""
    return _current.get() or _NULL_TASK
