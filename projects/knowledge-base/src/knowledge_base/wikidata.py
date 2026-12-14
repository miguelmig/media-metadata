"""Wikidata: stable identity for concepts, so notes merge across sources.

Resolution, most trusted first:

1. ``exact``: a Wikidata item whose English label, alias or Wikipedia title equals the concept
   name, found through the extractor's Wikipedia title, the name itself as a Wikipedia title
   (redirects followed), or a Wikidata name search.
2. ``broader``: the extractor's Wikipedia title exists, but names something broader or
   different (e.g. "Edge Diffraction" -> "Diffraction"). Kept as a *related* link only: it
   does not become the concept's identity, so two different concepts are never merged.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from knowledge_base.http import CachedJsonClient

API = "https://www.wikidata.org/w/api.php"
WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"

# Search hits that share a concept's name but are not concepts.
_NOT_A_CONCEPT = re.compile(
    r"\b(?:scientific|scholarly) article\b|\balbum\b|\bsingle by\b|\bsong\b|\bbook by\b|"
    r"\b\d{4} film\b|\bfilm directed\b|\bnovel\b|\bvideo game\b|\btelevision series\b|"
    r"\bepisode of\b|\bmusical group\b|\brock band\b|\bmagazine\b|\bjournal\b|"
    r"disambiguation page|\bfamily name\b|\bgiven name\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class WikidataItem:
    qid: str
    label: str
    description: str | None
    wikipedia_title: str | None
    wikipedia_url: str | None
    match: Literal["exact", "broader"]

    @property
    def url(self) -> str:
        return f"https://www.wikidata.org/wiki/{self.qid}"

    @property
    def title(self) -> str:
        """Best display name: the Wikipedia title (properly cased), else the label."""
        return self.wikipedia_title or self.label[:1].upper() + self.label[1:]


class ConceptResolver(Protocol):
    def prefetch(self, pairs: list[tuple[str, str | None]]) -> None:
        """Optional warm-up with every (name, wikipedia_title) about to be resolved."""
        ...

    def resolve(self, name: str, wikipedia_title: str | None) -> WikidataItem | None: ...


def norm(text: str) -> str:
    return re.sub(r"[\s\-_]+", " ", text).strip().casefold()


class Wikidata:
    """Resolves concepts with few requests: Wikimedia rate-limits many small calls (HTTP 429).

    Titles go through the Wikipedia API in batches of 50, which also follows capitalization
    and redirects ("Fly-By-Wire" -> "Fly-by-wire") and returns each article's Wikidata id.
    Items are then fetched in batches of 50. Only names that are still unresolved fall back
    to a Wikidata search, one request each. Call ``prefetch`` with every name up front.
    """

    BATCH = 50

    def __init__(self, client: CachedJsonClient) -> None:
        self.client = client
        self._title_qid: dict[str, str | None] = {}
        self._entities: dict[str, dict[str, Any] | None] = {}

    def prefetch(self, pairs: list[tuple[str, str | None]]) -> None:
        titles = {t for name, wiki in pairs for t in _candidate_titles(name, wiki)}
        self._ensure_titles(titles)

    def resolve(self, name: str, wikipedia_title: str | None) -> WikidataItem | None:
        self._ensure_titles(set(_candidate_titles(name, wikipedia_title)))
        by_title = self._entity_for_title(wikipedia_title) if wikipedia_title else None
        if by_title and norm(name) in _names(by_title):
            return _item(by_title, "exact")
        # The name itself as a title, sentence case first: Wikipedia titles are case-sensitive
        # after the first letter ("Control System" is an album, "Control system" the concept).
        for title in _candidate_titles(name, None):
            entity = self._entity_for_title(title)
            if entity and norm(name) in _names(entity):
                return _item(entity, "exact")
        if found := self._search_exact(name):
            return _item(found, "exact")
        return _item(by_title, "broader") if by_title else None

    # -- lookups -----------------------------------------------------------------
    def _entity_for_title(self, title: str) -> dict[str, Any] | None:
        qid = self._title_qid.get(title.strip())
        entity = self._entities.get(qid) if qid else None
        return None if entity is None or _is_not_a_concept(entity) else entity

    def _ensure_titles(self, titles: set[str]) -> None:
        todo = sorted(t.strip() for t in titles if t.strip() not in self._title_qid)
        for i in range(0, len(todo), self.BATCH):
            batch = todo[i : i + self.BATCH]
            data = self.client.get(
                WIKIPEDIA_API,
                {
                    "action": "query",
                    "titles": "|".join(batch),
                    "redirects": 1,
                    "prop": "pageprops",
                    "ppprop": "wikibase_item",
                    "format": "json",
                    "formatversion": 2,
                },
            )
            query = data.get("query", {})
            hops = {r["from"]: r["to"] for r in query.get("normalized", [])}
            hops |= {r["from"]: r["to"] for r in query.get("redirects", [])}
            page_qid = {
                p["title"]: p.get("pageprops", {}).get("wikibase_item")
                for p in query.get("pages", [])
            }
            for title in batch:
                seen, current = set(), title
                while current in hops and current not in seen:  # normalize, then redirect
                    seen.add(current)
                    current = hops[current]
                self._title_qid[title] = page_qid.get(current)
        self._ensure_entities({q for q in self._title_qid.values() if q})

    def _ensure_entities(self, qids: set[str]) -> None:
        todo = sorted(q for q in qids if q not in self._entities)
        for i in range(0, len(todo), self.BATCH):
            batch = todo[i : i + self.BATCH]
            data = self.client.get(
                API,
                {
                    "action": "wbgetentities",
                    "ids": "|".join(batch),
                    "props": "labels|descriptions|aliases|sitelinks/urls",
                    "languages": "en",
                    "sitefilter": "enwiki",
                    "format": "json",
                },
            )
            entities = data.get("entities", {})
            for qid in batch:
                entity = entities.get(qid)
                self._entities[qid] = entity if entity and "missing" not in entity else None

    def _search_exact(self, name: str) -> dict[str, Any] | None:
        data = self.client.get(
            API,
            {
                "action": "wbsearchentities",
                "search": name,
                "language": "en",
                "type": "item",
                "limit": 7,
                "format": "json",
            },
        )
        hits = [
            h
            for h in data.get("search", [])
            if norm(h.get("match", {}).get("text", "")) == norm(name)
            and not _NOT_A_CONCEPT.search(h.get("description", ""))
        ]
        self._ensure_entities({h["id"] for h in hits})
        for hit in hits:
            entity = self._entities.get(hit["id"])
            if entity and _is_not_a_concept(entity):
                continue
            # Prefer items with a Wikipedia article: better-known, and linkable.
            if entity and entity.get("sitelinks", {}).get("enwiki"):
                return entity
        return None


def _candidate_titles(name: str, wikipedia_title: str | None) -> list[str]:
    name = " ".join(name.split())
    titles = [wikipedia_title.strip()] if wikipedia_title and wikipedia_title.strip() else []
    if name:
        titles += [name[:1].upper() + name[1:].lower(), name]
    return list(dict.fromkeys(titles))


def _is_not_a_concept(entity: dict[str, Any]) -> bool:
    desc = entity.get("descriptions", {}).get("en", {}).get("value", "")
    return bool(_NOT_A_CONCEPT.search(desc))


def _names(entity: dict[str, Any]) -> set[str]:
    names = {norm(a["value"]) for a in entity.get("aliases", {}).get("en", [])}
    if label := entity.get("labels", {}).get("en"):
        names.add(norm(label["value"]))
    if site := entity.get("sitelinks", {}).get("enwiki"):
        names.add(norm(site["title"]))
    return names


def _item(entity: dict[str, Any], match: Literal["exact", "broader"]) -> WikidataItem:
    site = entity.get("sitelinks", {}).get("enwiki") or {}
    label = entity.get("labels", {}).get("en", {}).get("value") or entity["id"]
    return WikidataItem(
        qid=entity["id"],
        label=label,
        description=entity.get("descriptions", {}).get("en", {}).get("value"),
        wikipedia_title=site.get("title"),
        wikipedia_url=site.get("url"),
        match=match,
    )
