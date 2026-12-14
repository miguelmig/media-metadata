from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Annotated

import typer
from rich import box
from rich.logging import RichHandler
from rich.markup import escape
from rich.table import Table

from content_metadata import extractors as registry
from content_metadata import progress
from content_metadata.config import Settings
from content_metadata.pipeline import Pipeline
from content_metadata.storage import CsvRepository
from content_metadata.ui import RichReporter, console, report_table

app = typer.Typer(no_args_is_help=True, help="Generate metadata for audio/video content.")


_NOISY_LOGGERS = ("httpx", "LiteLLM", "litellm", "faster_whisper", "pyscenedetect")


def _quiet_noisy(record: logging.LogRecord) -> bool:
    """Drop third-party chatter below WARNING (their progress is shown as bars instead).

    A handler filter, not logger levels: some libraries reset their logger level on import,
    which happens lazily, after this setup.
    """
    if record.levelno >= logging.WARNING:
        return True
    return not any(record.name == n or record.name.startswith(n + ".") for n in _NOISY_LOGGERS)


def _setup_logging(verbose: bool) -> None:
    handler = RichHandler(
        console=console, show_path=False, rich_tracebacks=True, log_time_format="[%X]"
    )
    handler.addFilter(_quiet_noisy)
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO, format="%(message)s", handlers=[handler]
    )
    for noisy in _NOISY_LOGGERS:
        logging.getLogger(noisy).setLevel(logging.WARNING)


@app.command()
def run(
    uris: Annotated[list[str], typer.Argument(help="http(s):// (incl. YouTube), file:// or paths")],
    extractors: Annotated[
        str | None, typer.Option("--extractors", "-e", help="Comma-separated; default: all")
    ] = None,
    force: Annotated[bool, typer.Option("--force", help="Ignore cached results")] = False,
    data_dir: Annotated[Path | None, typer.Option(help="Where CSV tables are written")] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Run the pipeline on one or more URIs."""
    _setup_logging(verbose)
    settings = Settings()
    if data_dir is not None:
        settings = settings.model_copy(update={"data_dir": data_dir})
    names = [n.strip() for n in extractors.split(",") if n.strip()] if extractors else None
    try:
        registry.resolve(names)
    except (KeyError, ValueError) as exc:
        raise typer.BadParameter(str(exc.args[0]), param_hint="--extractors") from None

    pipeline = Pipeline(settings, CsvRepository(settings.data_dir), force=force)

    async def run_all() -> bool:
        ok = True
        for i, uri in enumerate(uris, 1):
            if len(uris) > 1:
                console.rule(f"[bold]{i}/{len(uris)}[/] [dim]{escape(uri)}[/]", align="left")
            try:
                report = await pipeline.run(uri, names)
            except Exception as exc:
                console.print(f"[bold red]✗[/] {escape(uri)}: {escape(str(exc))}")
                logging.getLogger("content_metadata").debug("Traceback", exc_info=True)
                ok = False
                continue
            console.print(report_table(report))
            ok &= report.ok
        return ok

    with RichReporter() as reporter, progress.use(reporter):
        ok = asyncio.run(run_all())
    console.print(f"Tables written to [bold]{escape(str(settings.data_dir.resolve()))}[/]")
    if not ok:
        raise typer.Exit(code=1)


@app.command("extractors")
def list_extractors() -> None:
    """List available extractors and their dependencies."""
    table = Table(box=box.ROUNDED, header_style="bold dim")
    for col in ("name", "version", "requires", "uses", "tables", "description"):
        table.add_column(col, style="bold" if col == "name" else None)
    for name in registry.resolve(None):
        cls = registry.get(name)
        table.add_row(
            name,
            cls.version,
            ", ".join(cls.requires),
            ", ".join(cls.uses),
            ", ".join(t.table_name for t in cls.tables),
            cls.description,
        )
    console.print(table)
