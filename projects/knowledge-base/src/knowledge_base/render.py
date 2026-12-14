"""Markdown for the four note types: source, concept, learning path and the vault index."""

from __future__ import annotations

from collections import defaultdict
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from content_metadata.extractors.formatting import fmt_ts
from knowledge_base.graph import LEVELS, ConceptNode, KnowledgeGraph, LearningPath, Source
from knowledge_base.openalex import Library, Work
from knowledge_base.vault import Note, slug

SOURCES, CONCEPTS, PATHS = "Sources", "Concepts", "Paths"
INDEX = "Knowledge Base"

_INSIGHT_HEADINGS = {
    "takeaway": "Key takeaways",
    "misconception": "Misconceptions corrected",
    "demonstration": "Demonstrations",
    "surprising_fact": "Surprising facts",
    "open_question": "Open questions",
}
_LEVEL_HEADINGS = {
    "foundational": "1 · Foundational",
    "intermediate": "2 · Intermediate",
    "advanced": "3 · Advanced",
}
_ENTITY_LABELS = {
    "PERSON": "People",
    "ORGANIZATION": "Organizations",
    "LOCATION": "Places",
    "PRODUCT": "Products",
    "WORK": "Works",
    "EVENT": "Events",
    "OTHER": "Other",
}
_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}


# -- links ---------------------------------------------------------------------
def timestamp_url(url: str | None, seconds: float) -> str | None:
    """Deep link into the media at ``seconds``: ``t=`` for YouTube, a media fragment for
    other web URLs, nothing for local files."""
    if not url:
        return None
    parts = urlsplit(url)
    t = max(0, int(seconds))
    if parts.hostname in _YOUTUBE_HOSTS:
        query = [(k, v) for k, v in parse_qsl(parts.query) if k != "t"] + [("t", f"{t}s")]
        return urlunsplit(parts._replace(query=urlencode(query), fragment=""))
    if parts.scheme in ("http", "https"):
        return urlunsplit(parts._replace(fragment=f"t={t}"))
    return None


def ts_link(source: Source, seconds: float) -> str:
    url = timestamp_url(source.bundle.url, seconds)
    return f"[▶ {fmt_ts(seconds)}]({url})" if url else f"`{fmt_ts(seconds)}`"


def wikilink(name: str) -> str:
    return f"[[{name}]]"


def path_name(path_topic_name: str) -> str:
    return f"Learning Path - {path_topic_name}"


def _work(w: Work) -> str:
    year = f" ({w.year})" if w.year else ""
    return f"[{w.title}]({w.url}){year} · cited {w.cited_by:,}"


def _title_key(w: Work) -> str:
    return " ".join(w.title.casefold().split())


def _short(text: str, limit: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


# -- source --------------------------------------------------------------------
def source_note(source: Source, graph: KnowledgeGraph) -> Note:
    b, c = source.bundle, source.bundle.content
    published = (
        f"{c.upload_date[:4]}-{c.upload_date[4:6]}-{c.upload_date[6:]}"
        if c.upload_date and len(c.upload_date) == 8
        else c.upload_date
    )
    meta = " · ".join(
        filter(
            None,
            [
                f"**{c.uploader}**" if c.uploader else None,
                published,
                fmt_ts(c.duration_s) if c.duration_s else None,
                f"[Watch]({b.url})" if b.url and b.url.startswith("http") else None,
            ],
        )
    )
    lines = [f"# {source.title}", "", meta, ""]

    if source.topics:
        lines += ["## Classification", ""]
        for i, t in enumerate(source.topics):
            label = "Primary" if i == 0 else "Also"
            path = f" → {wikilink(path_name(t.name))}" if i == 0 else ""
            lines.append(f"- {label}: [{t.name}]({t.url}) · {t.breadcrumb}{path}")
        if b.topics:
            lines.append(f"- Content topics: {', '.join(t.label for t in b.topics)}")
        lines.append("")

    by_kind = defaultdict(list)
    for ins in b.insights:
        by_kind[ins.kind].append(ins)
    if by_kind:
        lines += ["## Insights", ""]
        for kind, heading in _INSIGHT_HEADINGS.items():
            if not by_kind[kind]:
                continue
            lines += [f"### {heading}", ""]
            for ins in by_kind[kind]:
                lines.append(f"- **{ins.statement}** {ts_link(source, ins.start_s)}")
                if ins.detail:
                    prefix = "Corrects: " if kind == "misconception" else ""
                    lines.append(f"  {prefix}{ins.detail}")
            lines.append("")

    if b.concepts:
        lines += ["## Concepts", "", "| Concept | Level | Role | Explained |", "|---|---|---|---|"]
        for concept in b.concepts:
            node = graph.nodes[source.concept_keys[concept.idx]]
            level = node.effective_level or concept.level
            lines.append(
                f"| {wikilink(node.title)} | {level} | {concept.role} "
                f"| {ts_link(source, concept.first_s)} |"
            )
        lines.append("")

    if b.chapters:
        lines += ["## Chapters", ""]
        for ch in b.chapters:
            lines.append(f"- {ts_link(source, ch.start_s)} **{ch.title}**: {ch.summary}")
        lines.append("")

    if b.entities:
        lines += ["## Mentioned", ""]
        grouped = defaultdict(list)
        for e in b.entities:
            grouped[e.entity_type].append(e.name)
        for etype, label in _ENTITY_LABELS.items():
            if grouped[etype]:
                lines.append(f"- **{label}:** {', '.join(grouped[etype])}")
        lines.append("")

    primary = source.primary_topic
    frontmatter = {
        "type": "source",
        "title": source.title,
        "url": b.url,
        "uploader": c.uploader,
        "published": published,
        "duration": fmt_ts(c.duration_s) if c.duration_s else None,
        "content_id": b.content_id,
        "openalex_topics": [t.id for t in source.topics],
        "learning_path": wikilink(path_name(primary.name)) if primary else None,
        "tags": ["kb/source", *([f"kb/field/{slug(primary.field)}"] if primary else [])],
    }
    return Note(SOURCES, source.title, frontmatter, "\n".join(lines))


# -- concept -------------------------------------------------------------------
def concept_note(node: ConceptNode, graph: KnowledgeGraph, paths: list[LearningPath]) -> Note:
    status = "covered" if node.covered else ("mentioned" if node.occurrences else "assumed")
    lines = [f"# {node.title}", ""]
    if node.item and node.item.description:
        desc = node.item.description
        lines += [f"> {desc[:1].upper()}{desc[1:]}", ""]

    facts = [
        f"**Kind:** {node.kind}" if node.kind else None,
        f"**Level:** {node.effective_level}" if node.effective_level else None,
        f"[Wikipedia]({node.item.wikipedia_url})"
        if node.item and node.item.wikipedia_url
        else None,
        f"[Wikidata]({node.item.url})" if node.item else None,
    ]
    if any(facts):
        lines += [" · ".join(filter(None, facts)), ""]
    if node.related:
        url = node.related.wikipedia_url or node.related.url
        lines += [f"Related article: [{node.related.title}]({url})", ""]
    if status == "assumed":
        lines += [
            "_Assumed knowledge: needed by other concepts, but no source here explains it._",
            "",
        ]
    elif status == "mentioned":
        lines += ["_Mentioned, but not explained, by the sources here._", ""]

    explained = [o for o in node.occurrences if o.concept.definition]
    if explained:
        lines += ["## Definitions", ""]
        for o in explained:
            lines += [
                f"> {o.concept.definition}",
                f"> — {wikilink(o.source.title)} {ts_link(o.source, o.concept.first_s)}",
                "",
            ]

    prereqs = sorted((graph.nodes[k] for k in node.prerequisites), key=lambda n: n.title)
    if prereqs:
        lines += ["## Prerequisites", "", *(f"- {wikilink(p.title)}" for p in prereqs), ""]
    if dependents := graph.dependents(node.key):
        lines += ["## Leads to", "", *(f"- {wikilink(d.title)}" for d in dependents), ""]

    in_paths = [p for p in paths if any(node in lvl for lvl in p.levels.values())]
    if in_paths:
        lines += ["## Learning paths", ""]
        for p in in_paths:
            lines.append(f"- {wikilink(path_name(p.topic.name))} ({node.effective_level})")
        lines.append("")

    if node.occurrences:
        lines += ["## Sources", ""]
        for o in node.occurrences:
            when = ts_link(o.source, o.concept.first_s)
            lines.append(f"- {wikilink(o.source.title)}: {o.concept.role} {when}")
        lines.append("")

    aliases = sorted(n for n in node.names if n != node.title)
    frontmatter = {
        "type": "concept",
        "aliases": aliases,
        "kind": node.kind,
        "level": node.effective_level,
        "status": status,
        "wikidata": node.item.qid if node.item else None,
        "wikipedia": node.item.wikipedia_url if node.item else None,
        "sources": sorted({wikilink(o.source.title) for o in node.occurrences}),
        "tags": [
            "kb/concept",
            f"kb/status/{status}",
            *([f"kb/level/{node.effective_level}"] if node.effective_level else []),
        ],
    }
    return Note(CONCEPTS, node.title, frontmatter, "\n".join(lines))


# -- learning path ---------------------------------------------------------------
def path_note(path: LearningPath, library: Library, checked: set[str], max_deeper: int = 3) -> Note:
    t = path.topic
    lines = [
        f"# {path_name(t.name)}",
        "",
        f"[{t.name}]({t.url}) · {t.breadcrumb}",
        "",
        "Sources: " + ", ".join(wikilink(s.title) for s in path.sources),
        "",
        "Tick concepts off as you learn them: kb keeps the ticks when it regenerates this note.",
        "",
    ]

    if path.assumed:
        lines += [
            "## 0 · Before you start",
            "",
            "Needed by this path, but not explained by its sources:",
            "",
        ]
        for n in path.assumed:
            elsewhere = sorted(
                {o.source.title for o in n.occurrences if o.concept.role != "mentioned"}
            )
            extra = [f"explained in {', '.join(map(wikilink, elsewhere))}"] if elsewhere else []
            if n.wikipedia_url:
                extra.append(f"[Wikipedia]({n.wikipedia_url})")
            suffix = "".join(f" · {e}" for e in extra)
            lines.append(f"- {_box(n, checked)} {wikilink(n.title)}{suffix}")
        lines.append("")

    for lvl in LEVELS:
        if not path.levels[lvl]:
            continue
        lines += [f"## {_LEVEL_HEADINGS[lvl]}", ""]
        for n in path.levels[lvl]:
            occ = next(
                (o for o in n.occurrences if o.source in path.sources and o.concept.definition),
                None,
            )
            detail = (
                f": {_short(occ.concept.definition)} {ts_link(occ.source, occ.concept.first_s)}"
                if occ
                else ""
            )
            lines.append(f"- {_box(n, checked)} {wikilink(n.title)}{detail}")
        lines.append("")

    if path.mentioned:
        lines += [
            "## Also mentioned",
            "",
            ", ".join(wikilink(n.title) for n in path.mentioned),
            "",
        ]

    lines += ["## Next steps", ""]
    if reviews := library.reviews(t.id):
        lines += ["### Overviews", "", "Most-cited reviews on this topic (OpenAlex):", ""]
        lines += [f"- {_work(w)}" for w in reviews]
        lines.append("")

    deeper_level = "advanced" if path.levels["advanced"] else "intermediate"
    targets = [n for n in path.levels[deeper_level] if n.role == "core"][:max_deeper]
    topic_ids = list(dict.fromkeys(t.id for s in path.sources for t in s.topics))
    seen: set[str] = {_title_key(w) for w in reviews}
    deeper: list[str] = []
    for n in targets:
        works = []
        for w in library.works_about(n.title, topic_ids, n=3):
            if _title_key(w) not in seen and len(works) < 2:  # skip other editions
                seen.add(_title_key(w))
                works.append(w)
        deeper += [f"- {wikilink(n.title)}: {_work(w)}" for w in works]
    if deeper:
        lines += [
            "### Go deeper",
            "",
            f"Key works on the {deeper_level} concepts:",
            "",
            *deeper,
            "",
        ]

    if path.open_questions:
        lines += ["### Open questions", ""]
        for s, q in path.open_questions:
            lines.append(f"- {q.statement} {ts_link(s, q.start_s)}")
        lines.append("")

    frontmatter = {
        "type": "learning-path",
        "openalex_topic": t.id,
        "domain": t.domain,
        "field": t.field,
        "subfield": t.subfield,
        "sources": [wikilink(s.title) for s in path.sources],
        "tags": ["kb/learning-path", f"kb/field/{slug(t.field)}"],
    }
    return Note(PATHS, path_name(t.name), frontmatter, "\n".join(lines))


def _box(node: ConceptNode, checked: set[str]) -> str:
    return "[x]" if node.title in checked else "[ ]"


# -- index ---------------------------------------------------------------------------
def index_note(graph: KnowledgeGraph, paths: list[LearningPath]) -> Note:
    covered = [n for n in graph.nodes.values() if n.covered]
    counts = {lvl: sum(n.effective_level == lvl for n in covered) for lvl in LEVELS}
    lines = [
        f"# {INDEX}",
        "",
        f"{len(graph.sources)} sources · {len(covered)} concepts explained "
        f"({', '.join(f'{v} {k}' for k, v in counts.items())})",
        "",
        "## Learning paths",
        "",
        *(
            f"- {wikilink(path_name(p.topic.name))}: {p.topic.breadcrumb} · "
            f"{len(p.sources)} source(s)"
            for p in paths
        ),
        "",
        "## Sources",
        "",
        *(f"- {wikilink(s.title)}" for s in sorted(graph.sources, key=lambda s: s.title)),
    ]
    return Note("", INDEX, {"type": "index", "tags": ["kb/index"]}, "\n".join(lines))
