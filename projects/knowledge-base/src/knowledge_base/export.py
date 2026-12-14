"""Build the knowledge graph from the manifest's sources and write every note."""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field

import httpx

from knowledge_base.graph import KnowledgeGraph, Source
from knowledge_base.openalex import Library, OpenAlexTopic, Work
from knowledge_base.render import concept_note, index_note, path_name, path_note, source_note
from knowledge_base.store import MetadataStore, SourceBundle
from knowledge_base.vault import Note, Vault, note_name
from knowledge_base.wikidata import ConceptResolver, WikidataItem

log = logging.getLogger(__name__)


@dataclass
class ExportReport:
    sources: int = 0
    concepts: int = 0
    paths: int = 0
    notes: Counter[str] = field(default_factory=Counter)  # status -> count
    warnings: list[str] = field(default_factory=list)


class SafeResolver:
    """Network failures degrade to "unresolved" instead of aborting the export."""

    def __init__(self, inner: ConceptResolver, report: ExportReport) -> None:
        self.inner, self.report = inner, report

    def prefetch(self, pairs: list[tuple[str, str | None]]) -> None:
        try:
            self.inner.prefetch(pairs)
        except httpx.HTTPError as e:
            self.report.warnings.append(f"Wikidata batch lookup failed: {e}")

    def resolve(self, name: str, wikipedia_title: str | None) -> WikidataItem | None:
        try:
            return self.inner.resolve(name, wikipedia_title)
        except httpx.HTTPError as e:
            self.report.warnings.append(f"Wikidata lookup failed for {name!r}: {e}")
            return None


class SafeLibrary:
    def __init__(self, inner: Library, report: ExportReport) -> None:
        self.inner, self.report = inner, report

    def classify(self, queries: list[tuple[str, float]], k: int = 3) -> list[OpenAlexTopic]:
        try:
            return self.inner.classify(queries, k)
        except httpx.HTTPError as e:
            self.report.warnings.append(f"OpenAlex classification failed: {e}")
            return []

    def reviews(self, topic_id: str, n: int = 3) -> list[Work]:
        try:
            return self.inner.reviews(topic_id, n)
        except httpx.HTTPError as e:
            self.report.warnings.append(f"OpenAlex reviews failed for {topic_id}: {e}")
            return []

    def works_about(self, phrase: str, topic_ids: list[str], n: int = 3) -> list[Work]:
        try:
            return self.inner.works_about(phrase, topic_ids, n)
        except httpx.HTTPError as e:
            self.report.warnings.append(f"OpenAlex works failed for {phrase!r}: {e}")
            return []


def classification_queries(bundle: SourceBundle) -> list[tuple[str, float]]:
    """What to search OpenAlex Topics with: the content's topics, weighted by relevance, and
    its core concepts at a lower weight."""
    queries = [(t.label, t.relevance) for t in bundle.topics[:6]]
    queries += [(c.name, 0.5) for c in bundle.concepts if c.role == "core"][:8]
    return queries


def export(
    store: MetadataStore,
    vault: Vault,
    content_ids: list[str],
    resolver: ConceptResolver,
    library: Library,
) -> ExportReport:
    report = ExportReport()
    resolver = SafeResolver(resolver, report)
    library = SafeLibrary(library, report)
    graph = KnowledgeGraph(resolver)

    bundles = [store.bundle(cid) for cid in content_ids]
    resolver.prefetch(
        [(c.name, c.wikipedia_title) for b in bundles for c in b.concepts]
        + [(p.prerequisite, None) for b in bundles for p in b.prerequisites]
    )

    names: Counter[str] = Counter()
    for bundle in bundles:
        cid = bundle.content_id
        if not bundle.concepts and not bundle.insights:
            report.warnings.append(
                f"{bundle.title}: no concepts or insights yet; run "
                f"`cm run <uri> -e concepts,insights` first"
            )
        title = note_name(bundle.title)
        names[title] += 1
        if names[title] > 1:  # two contents with the same title
            title = f"{title} ({cid[:8]})"
        topics = library.classify(classification_queries(bundle))
        graph.add_source(Source(bundle=bundle, title=title, topics=topics))
    graph.finalize()
    _dedupe_titles(graph)
    paths = graph.paths()

    notes: list[Note] = [source_note(s, graph) for s in graph.sources]
    notes += [concept_note(n, graph, paths) for n in graph.nodes.values()]
    for p in paths:
        checked = vault.checked("Paths", path_name(p.topic.name))
        notes.append(path_note(p, library, checked))
    notes.append(index_note(graph, paths))

    for note in notes:
        report.notes[vault.write(note)] += 1
    report.sources, report.concepts, report.paths = len(graph.sources), len(graph.nodes), len(paths)
    return report


def _dedupe_titles(graph: KnowledgeGraph) -> None:
    """Concept note names must be unique (and filename-safe)."""
    taken: set[str] = set()
    for node in sorted(graph.nodes.values(), key=lambda n: (n.item is None, n.title)):
        name = note_name(node.title)
        if name.casefold() in taken:
            suffix = node.item.qid if node.item else node.kind or "concept"
            name = f"{name} ({suffix})"
        taken.add(name.casefold())
        node.title = name
