from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from content_metadata.config import Settings
from knowledge_base.export import export
from knowledge_base.http import CachedJsonClient
from knowledge_base.openalex import OpenAlex, OpenAlexTopic, Work
from knowledge_base.store import MetadataStore
from knowledge_base.vault import Vault
from knowledge_base.wikidata import Wikidata, WikidataItem

app = typer.Typer(
    no_args_is_help=True,
    help="Turn content-metadata output into Markdown notes for a Second Brain.",
)
console = Console()

DataOpt = Annotated[
    Path | None, typer.Option("--data", help="content-metadata data dir (default: CM_DATA_DIR)")
]


class _Offline:
    def prefetch(self, pairs: list[tuple[str, str | None]]) -> None:
        pass

    def resolve(self, name: str, wikipedia_title: str | None) -> WikidataItem | None:
        return None

    def classify(self, queries: list[tuple[str, float]], k: int = 3) -> list[OpenAlexTopic]:
        return []

    def reviews(self, topic_id: str, n: int = 3) -> list[Work]:
        return []

    def works_about(self, phrase: str, topic_ids: list[str], n: int = 3) -> list[Work]:
        return []


@app.command("export")
def export_cmd(
    queries: Annotated[
        list[str] | None,
        typer.Argument(help="Contents to add: content_id prefix, source URL or title substring"),
    ] = None,
    vault_dir: Annotated[Path, typer.Option("--vault", "-v", help="Vault folder")] = Path("vault"),
    data: DataOpt = None,
    all_: Annotated[
        bool, typer.Option("--all", help="Add every content that has concepts or insights")
    ] = False,
    offline: Annotated[
        bool, typer.Option(help="Skip Wikidata and OpenAlex (no identity, paths or reading)")
    ] = False,
) -> None:
    """Add contents to the vault's manifest, then (re)generate every note.

    With no arguments, refreshes the notes of the contents already in the vault.
    """
    settings = Settings()
    store = MetadataStore(data or settings.data_dir)
    vault = Vault(vault_dir)

    wanted: list[str] = []
    for q in queries or []:
        found = store.find(q)
        if not found:
            raise typer.BadParameter(f"No content matches {q!r}. See `kb list`.")
        if len(found) > 1:
            titles = ", ".join(f"{c.content_id[:8]} {c.title!r}" for c in found)
            raise typer.BadParameter(f"{q!r} is ambiguous: {titles}")
        wanted.append(found[0].content_id)
    if all_:
        wanted += [
            c.content_id
            for c in store.contents()
            if store.has(c.content_id, "concepts") or store.has(c.content_id, "insights")
        ]
    content_ids = vault.add_sources(wanted)
    if not content_ids:
        console.print("Nothing to export: pass a content, or --all. See `kb list`.")
        raise typer.Exit(1)

    client = None
    if offline:
        resolver = library = _Offline()
    else:
        client = CachedJsonClient(
            settings.cache_dir / "knowledge-base", user_agent=os.environ.get("KB_USER_AGENT")
        )
        resolver = Wikidata(client)
        library = OpenAlex(client, api_key=os.environ.get("OPENALEX_API_KEY"))
    try:
        with console.status("Building notes (Wikidata, OpenAlex)…"):
            report = export(store, vault, content_ids, resolver, library)
    finally:
        if client:
            client.close()

    if client and client.stats:
        st = client.stats
        console.print(
            f"[dim]HTTP: {st['requests']} requests, {st['cached']} cached, "
            f"{st['retries']} retries ({st['wait_s']}s waiting)[/]"
        )
    for w in report.warnings:
        console.print(f"[yellow]warning[/] {w}")
    notes = ", ".join(f"{n} {status}" for status, n in sorted(report.notes.items()))
    console.print(
        f"{report.sources} sources · {report.concepts} concepts · {report.paths} learning paths"
        f" → {vault_dir.resolve()} ({notes})"
    )


@app.command("list")
def list_cmd(data: DataOpt = None) -> None:
    """Contents in the metadata store, and whether they are ready to export."""
    store = MetadataStore(data or Settings().data_dir)
    table = Table("content_id", "title", "concepts", "insights")
    for c in store.contents():
        mark = {True: "[green]✓[/]", False: "[dim]-[/]"}
        table.add_row(
            c.content_id[:12],
            c.title or c.source_uri,
            mark[store.has(c.content_id, "concepts")],
            mark[store.has(c.content_id, "insights")],
        )
    console.print(table)
