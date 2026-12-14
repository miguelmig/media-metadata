"""OpenAlex: where a source sits in academic knowledge (Topics), and what to read next (Works).

Topics form a 4-level hierarchy, domain > field > subfield > topic. A source is classified by
searching Topics with its topic labels and core concepts, then voting with rank-discounted
weights. Reading lists are real, cited works, never generated text.

Without an API key, OpenAlex gives a small shared daily budget per IP: set
``OPENALEX_API_KEY`` for heavier use. All responses are cached on disk.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Protocol

from knowledge_base.http import CachedJsonClient

API = "https://api.openalex.org"


@dataclass(frozen=True)
class OpenAlexTopic:
    id: str  # short id, e.g. "T10739"
    name: str
    subfield: str
    field: str
    domain: str
    score: float = 0.0

    @property
    def url(self) -> str:
        return f"https://openalex.org/{self.id}"

    @property
    def breadcrumb(self) -> str:
        return f"{self.domain} › {self.field} › {self.subfield}"  # noqa: RUF001


@dataclass(frozen=True)
class Work:
    title: str
    year: int | None
    cited_by: int
    url: str  # DOI if any, else the OpenAlex page
    kind: str | None


class Library(Protocol):
    def classify(self, queries: list[tuple[str, float]], k: int = 3) -> list[OpenAlexTopic]: ...
    def reviews(self, topic_id: str, n: int = 3) -> list[Work]: ...
    def works_about(self, phrase: str, topic_ids: list[str], n: int = 3) -> list[Work]: ...


class OpenAlex:
    def __init__(self, client: CachedJsonClient, api_key: str | None = None) -> None:
        self.client = client
        self.api_key = api_key

    def classify(self, queries: list[tuple[str, float]], k: int = 3) -> list[OpenAlexTopic]:
        scores: dict[str, float] = defaultdict(float)
        topics: dict[str, OpenAlexTopic] = {}
        for text, weight in queries:
            for rank, raw in enumerate(self._get("topics", {"search": text, "per-page": 5})):
                topic = _topic(raw)
                topics[topic.id] = topic
                scores[topic.id] += weight / (rank + 1)
        best = sorted(scores, key=scores.__getitem__, reverse=True)[:k]
        return [OpenAlexTopic(**{**topics[t].__dict__, "score": round(scores[t], 3)}) for t in best]

    def reviews(self, topic_id: str, n: int = 3) -> list[Work]:
        """Most-cited review works whose primary topic is ``topic_id``: good overviews."""
        return self._works(
            {"filter": f"primary_topic.id:{topic_id},type:review", "sort": "cited_by_count:desc"},
            n,
        )

    def works_about(self, phrase: str, topic_ids: list[str], n: int = 3) -> list[Work]:
        """Most relevant cited works mentioning ``phrase`` in title or abstract, within
        ``topic_ids``: the phrase alone matches unrelated fields ("edge alignment" is also a
        computer-vision and a semiconductor term)."""
        if not topic_ids:
            return []
        clean = phrase.replace('"', "").replace(",", " ")
        scope = "|".join(topic_ids)
        return self._works(
            {"filter": f'title_and_abstract.search:"{clean}",topics.id:{scope},cited_by_count:>5'},
            n,
        )

    def _works(self, params: dict[str, Any], n: int) -> list[Work]:
        select = "id,display_name,publication_year,cited_by_count,doi,type"
        rows = self._get("works", {**params, "per-page": n, "select": select})
        return [
            Work(
                title=r.get("display_name") or "(untitled)",
                year=r.get("publication_year"),
                cited_by=r.get("cited_by_count") or 0,
                url=r.get("doi") or r["id"],
                kind=r.get("type"),
            )
            for r in rows
        ]

    def _get(self, path: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        if self.api_key:
            params = {**params, "api_key": self.api_key}
        return self.client.get(f"{API}/{path}", params).get("results", [])


def _topic(raw: dict[str, Any]) -> OpenAlexTopic:
    return OpenAlexTopic(
        id=raw["id"].rsplit("/", 1)[-1],
        name=raw["display_name"],
        subfield=raw["subfield"]["display_name"],
        field=raw["field"]["display_name"],
        domain=raw["domain"]["display_name"],
    )
