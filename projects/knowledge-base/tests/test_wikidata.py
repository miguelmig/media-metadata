from typing import Any

from knowledge_base.wikidata import Wikidata


def _entity(qid: str, label: str, title: str | None, aliases: tuple[str, ...] = ()) -> dict:
    return {
        "id": qid,
        "labels": {"en": {"value": label}},
        "descriptions": {"en": {"value": f"about {label}"}},
        "aliases": {"en": [{"value": a} for a in aliases]},
        "sitelinks": {"enwiki": {"title": title, "url": f"https://en.wikipedia.org/wiki/{title}"}}
        if title
        else {},
    }


ENTITIES = {
    "Q1": _entity("Q1", "radar cross section", "Radar cross section", ("RCS",)),
    "Q2": _entity("Q2", "diffraction", "Diffraction"),
    "Q3": _entity("Q3", "fly-by-wire", "Fly-by-wire"),
    "Q8": _entity("Q8", "Fly By Wire", None),  # no article
    "Q5": _entity("Q5", "Control System", "Control System"),
    "Q6": _entity("Q6", "control system", "Control system"),
}
ENTITIES["Q5"]["descriptions"]["en"]["value"] = "2012 studio album by Ab-Soul"
# Wikipedia: capitalization/redirect hops, then article -> Wikidata id.
HOPS = {"Radar cross-section": "Radar cross section", "Radar Cross-Section": "Radar cross section"}
ARTICLES = {
    "Radar cross section": "Q1",
    "Diffraction": "Q2",
    "Fly-by-wire": "Q3",
    "Control System": "Q5",
    "Control system": "Q6",
}
SEARCH = {
    "Fly-By-Wire": [
        {"id": "Q9", "description": "2013 studio album", "match": {"text": "Fly By Wire"}},
        {"id": "Q8", "description": "a concept", "match": {"text": "Fly By Wire"}},
        {"id": "Q3", "description": "flight control system", "match": {"text": "fly-by-wire"}},
    ],
    "Edge Diffraction": [
        {"id": "Q7", "description": "scientific article", "match": {"text": "Edge diffraction"}},
    ],
}


class CannedClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def get(self, url: str, params: dict[str, Any]) -> Any:
        self.calls.append(params)
        if params["action"] == "wbsearchentities":
            return {"search": SEARCH.get(params["search"], [])}
        if params["action"] == "query":
            titles = params["titles"].split("|")
            redirects = [{"from": t, "to": HOPS[t]} for t in titles if t in HOPS]
            pages = [
                {"title": t, "pageprops": {"wikibase_item": ARTICLES[t]}}
                if t in ARTICLES
                else {"title": t, "missing": True}
                for t in {HOPS.get(t, t) for t in titles}
            ]
            return {"query": {"redirects": redirects, "pages": pages}}
        ids = params["ids"].split("|")
        return {"entities": {q: ENTITIES[q] for q in ids if q in ENTITIES}}


def test_exact_via_wikipedia_title_normalizes_hyphens():
    item = Wikidata(CannedClient()).resolve("Radar Cross-Section", "Radar cross-section")  # type: ignore[arg-type]
    assert item and (item.qid, item.match, item.title) == ("Q1", "exact", "Radar cross section")


def test_search_skips_non_concepts_and_items_without_article():
    item = Wikidata(CannedClient()).resolve("Fly-By-Wire", None)  # type: ignore[arg-type]
    assert item and (item.qid, item.match) == ("Q3", "exact")


def test_broader_title_is_flagged_not_exact():
    item = Wikidata(CannedClient()).resolve("Edge Diffraction", "Diffraction")  # type: ignore[arg-type]
    assert item and (item.qid, item.match) == ("Q2", "broader")


def test_unresolved():
    assert Wikidata(CannedClient()).resolve("Edge Current", None) is None  # type: ignore[arg-type]


def test_prefetch_batches_requests():
    client = CannedClient()
    wd = Wikidata(client)  # type: ignore[arg-type]
    pairs = [
        ("Radar Cross-Section", "Radar cross-section"),
        ("Diffraction", None),
        ("Fly-By-Wire", None),
    ]
    wd.prefetch(pairs)
    assert [c["action"] for c in client.calls] == ["query", "wbgetentities"]
    n = len(client.calls)
    assert wd.resolve("Radar Cross-Section", "Radar cross-section").qid == "Q1"  # type: ignore[union-attr]
    assert wd.resolve("Diffraction", None).qid == "Q2"  # type: ignore[union-attr]
    assert len(client.calls) == n  # served from memory


def test_name_as_title_prefers_sentence_case_and_skips_works():
    item = Wikidata(CannedClient()).resolve("Control System", None)  # type: ignore[arg-type]
    assert item and (item.qid, item.title) == ("Q6", "Control system")
