"""The knowledge model: concepts merged across sources, with levels and prerequisite order.

- A concept's identity is its Wikidata item when the match is exact, else its normalized name.
  Any name a concept was seen under maps back to it, so a prerequisite named in one source
  links to the concept explained in another.
- Levels: the extractor rates each concept on its own, which is not always consistent with
  the prerequisites ("foundational" built on "intermediate"). The *effective* level is the
  highest of a concept's own level and the effective levels of its covered prerequisites.
- Concepts no source explains, but that others need, are *assumed knowledge*.
"""

from __future__ import annotations

import heapq
from collections import defaultdict
from dataclasses import dataclass, field

from content_metadata.extractors.concepts import ConceptRow
from content_metadata.extractors.insights import InsightRow
from knowledge_base.openalex import OpenAlexTopic
from knowledge_base.store import SourceBundle
from knowledge_base.wikidata import ConceptResolver, WikidataItem, norm

LEVELS = ("foundational", "intermediate", "advanced")
_RANK = {lvl: i for i, lvl in enumerate(LEVELS)}
_ROLE_RANK = {"core": 0, "supporting": 1, "mentioned": 2}


@dataclass
class Occurrence:
    source: Source
    concept: ConceptRow


@dataclass
class ConceptNode:
    key: str
    title: str
    item: WikidataItem | None = None  # exact identity
    related: WikidataItem | None = None  # broader article, linked but not merged
    names: set[str] = field(default_factory=set)
    occurrences: list[Occurrence] = field(default_factory=list)
    prerequisites: set[str] = field(default_factory=set)  # node keys
    effective_level: str | None = None

    @property
    def covered(self) -> bool:
        """Explained by at least one source (not only mentioned or assumed)."""
        return any(o.concept.role != "mentioned" for o in self.occurrences)

    @property
    def level(self) -> str | None:
        levels = [o.concept.level for o in self.occurrences]
        return max(levels, key=_RANK.__getitem__) if levels else None

    @property
    def role(self) -> str | None:
        roles = [o.concept.role for o in self.occurrences]
        return min(roles, key=_ROLE_RANK.__getitem__) if roles else None

    @property
    def kind(self) -> str | None:
        return self.occurrences[0].concept.kind if self.occurrences else None

    @property
    def wikipedia_url(self) -> str | None:
        return self.item.wikipedia_url if self.item else None

    def first_s(self) -> float:
        return min((o.concept.first_s for o in self.occurrences), default=float("inf"))


@dataclass
class Source:
    bundle: SourceBundle
    title: str  # note name
    topics: list[OpenAlexTopic] = field(default_factory=list)
    concept_keys: dict[int, str] = field(default_factory=dict)  # ConceptRow.idx -> node key

    @property
    def primary_topic(self) -> OpenAlexTopic | None:
        return self.topics[0] if self.topics else None


@dataclass
class LearningPath:
    topic: OpenAlexTopic
    sources: list[Source]
    levels: dict[str, list[ConceptNode]]  # level -> concepts in prerequisite order
    mentioned: list[ConceptNode]
    assumed: list[ConceptNode]
    open_questions: list[tuple[Source, InsightRow]]


class KnowledgeGraph:
    def __init__(self, resolver: ConceptResolver) -> None:
        self.resolver = resolver
        self.nodes: dict[str, ConceptNode] = {}
        self.sources: list[Source] = []
        self._by_name: dict[str, str] = {}

    # -- building --------------------------------------------------------------
    def add_source(self, source: Source) -> None:
        self.sources.append(source)
        b = source.bundle
        for c in b.concepts:
            node = self._node_for(c.name, c.wikipedia_title)
            node.occurrences.append(Occurrence(source, c))
            source.concept_keys[c.idx] = node.key
        for edge in b.prerequisites:
            if (key := source.concept_keys.get(edge.concept_idx)) is None:
                continue
            if edge.prerequisite_idx is not None and edge.prerequisite_idx in source.concept_keys:
                pre = source.concept_keys[edge.prerequisite_idx]
            else:
                pre = self._node_for(edge.prerequisite, None).key
            if pre != key:
                self.nodes[key].prerequisites.add(pre)

    def _node_for(self, name: str, wikipedia_title: str | None) -> ConceptNode:
        n = norm(name)
        if (key := self._by_name.get(n)) is not None:
            node = self.nodes[key]
            if node.related is None and node.item is None and wikipedia_title:
                node.related = self._broader(name, wikipedia_title)
            return node

        item = self.resolver.resolve(name, wikipedia_title)
        exact = item if item and item.match == "exact" else None
        key = f"wd:{exact.qid}" if exact else f"name:{n}"
        if (node := self.nodes.get(key)) is None:
            node = self.nodes[key] = ConceptNode(
                key=key,
                title=exact.title if exact else name.strip(),
                item=exact,
                related=item if item and not exact else None,
            )
        node.names.add(name.strip())
        aliases = {n, norm(exact.label), norm(exact.title)} if exact else {n}
        for alias in aliases:
            self._by_name.setdefault(alias, key)
        return node

    def _broader(self, name: str, wikipedia_title: str) -> WikidataItem | None:
        item = self.resolver.resolve(name, wikipedia_title)
        return item if item and item.match == "broader" else None

    # -- analysis --------------------------------------------------------------
    def finalize(self) -> None:
        """Compute effective levels. Call once all sources are added."""
        done: dict[str, str | None] = {}

        def visit(key: str, stack: frozenset[str]) -> str | None:
            if key in done:
                return done[key]
            node = self.nodes[key]
            levels = [node.level] if node.level and node.covered else []
            for pre in node.prerequisites - stack:
                if (lvl := visit(pre, stack | {key})) is not None:
                    levels.append(lvl)
            result = max(levels, key=_RANK.__getitem__) if levels and node.covered else None
            done[key] = node.effective_level = result
            return result

        for key in self.nodes:
            visit(key, frozenset())

    def dependents(self, key: str) -> list[ConceptNode]:
        return sorted(
            (n for n in self.nodes.values() if key in n.prerequisites), key=lambda n: n.title
        )

    def ordered(self, keys: set[str]) -> list[ConceptNode]:
        """``keys`` in prerequisite order (Kahn); ties broken by first appearance, then title.
        Cycles are broken at the earliest-appearing concept."""
        nodes = {k: self.nodes[k] for k in keys}
        indegree = {k: len(n.prerequisites & keys) for k, n in nodes.items()}
        children: dict[str, list[str]] = defaultdict(list)
        for k, n in nodes.items():
            for pre in n.prerequisites & keys:
                children[pre].append(k)

        def prio(k: str) -> tuple[float, str]:
            return (nodes[k].first_s(), nodes[k].title)

        heap = [(prio(k), k) for k, d in indegree.items() if d == 0]
        heapq.heapify(heap)
        out: list[ConceptNode] = []
        remaining = set(keys)
        while remaining:
            if not heap:  # cycle: release the earliest remaining concept
                k = min(remaining, key=prio)
                heap.append((prio(k), k))
            _, k = heapq.heappop(heap)
            if k not in remaining:
                continue
            remaining.discard(k)
            out.append(nodes[k])
            for child in children[k]:
                indegree[child] -= 1
                if indegree[child] <= 0 and child in remaining:
                    heapq.heappush(heap, (prio(child), child))
        return out

    def paths(self) -> list[LearningPath]:
        """One learning path per primary OpenAlex topic of the sources."""
        groups: dict[str, list[Source]] = defaultdict(list)
        topics: dict[str, OpenAlexTopic] = {}
        for s in self.sources:
            if (t := s.primary_topic) is not None:
                groups[t.id].append(s)
                topics[t.id] = t

        paths = []
        for tid, sources in groups.items():
            keys = {k for s in sources for k in s.concept_keys.values()}
            # Taught by *these* sources: a concept explained only in another path's sources
            # is a prerequisite here, not part of this path.
            taught = {
                s.concept_keys[c.idx]
                for s in sources
                for c in s.bundle.concepts
                if c.role != "mentioned"
            }
            mentioned = keys - taught
            needed = {p for k in taught for p in self.nodes[k].prerequisites}
            assumed = (needed - taught) | {k for k in mentioned if k in needed}
            levels = {
                lvl: self.ordered({k for k in taught if self.nodes[k].effective_level == lvl})
                for lvl in LEVELS
            }
            questions = [
                (s, i) for s in sources for i in s.bundle.insights if i.kind == "open_question"
            ]
            paths.append(
                LearningPath(
                    topic=topics[tid],
                    sources=sources,
                    levels=levels,
                    mentioned=sorted(
                        (self.nodes[k] for k in mentioned - assumed), key=lambda n: n.title
                    ),
                    assumed=sorted((self.nodes[k] for k in assumed), key=lambda n: n.title),
                    open_questions=questions,
                )
            )
        return sorted(paths, key=lambda p: p.topic.name)
