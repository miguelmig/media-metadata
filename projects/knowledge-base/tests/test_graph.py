from knowledge_base.graph import KnowledgeGraph, Source
from knowledge_base.store import MetadataStore

from .conftest import RADAR, WAVES, FakeLibrary, FakeResolver


def _graph(data_dir) -> KnowledgeGraph:
    store = MetadataStore(data_dir)
    graph = KnowledgeGraph(FakeResolver())
    lib = FakeLibrary()
    for cid in ("aaaa1111", "bbbb2222"):
        b = store.bundle(cid)
        queries = [(t.label, 1.0) for t in b.topics] + [(c.name, 0.5) for c in b.concepts]
        graph.add_source(Source(bundle=b, title=b.title, topics=lib.classify(queries)))
    graph.finalize()
    return graph


def test_identity_merges_across_sources(data_dir):
    g = _graph(data_dir)
    wave = g.nodes["wd:Q1"]
    assert wave.title == "Wave interference"  # canonical Wikipedia title
    assert wave.names == {"Wave Interference", "Interference"}
    assert [o.source.title for o in wave.occurrences] == ["Waves 101", "Radar: how it sees"]
    assert wave.covered and wave.role == "core"


def test_broader_wikipedia_match_is_related_not_identity(data_dir):
    edge = _graph(data_dir).nodes["name:edge diffraction"]
    assert edge.item is None
    assert edge.related is not None and edge.related.title == "Diffraction"


def test_prerequisites_link_across_sources_and_lift_levels(data_dir):
    g = _graph(data_dir)
    keller = g.nodes["name:keller cone"]
    # Radar video names "Edge Diffraction" without explaining it: links to the Waves video's node.
    assert keller.prerequisites == {"name:edge diffraction"}
    rcs = g.nodes["wd:Q2"]
    assert rcs.prerequisites == {"wd:Q1", "wd:Q3"}
    assert g.nodes["wd:Q3"].effective_level is None  # assumed knowledge has no level
    assert rcs.effective_level == "foundational"
    assert g.nodes["name:edge diffraction"].effective_level == "intermediate"
    assert keller.effective_level == "advanced"


def test_paths_split_by_primary_topic(data_dir):
    paths = {p.topic.id: p for p in _graph(data_dir).paths()}
    assert set(paths) == {WAVES.id, RADAR.id}

    waves = paths[WAVES.id]
    assert [n.title for n in waves.levels["foundational"]] == ["Wave interference"]
    assert [n.title for n in waves.levels["intermediate"]] == ["Edge Diffraction"]
    assert [q.statement for _, q in waves.open_questions] == ["What about curves?"]

    radar = paths[RADAR.id]
    assert [n.title for n in radar.levels["foundational"]] == ["Radar cross section"]
    assert [n.title for n in radar.levels["advanced"]] == ["Keller Cone"]
    # Explained only by the other path's source, or by none: prerequisites of this path.
    assert [n.title for n in radar.assumed] == [
        "Edge Diffraction",
        "Logarithm",
        "Wave interference",
    ]


def test_ordered_respects_prerequisites_then_time(data_dir):
    g = _graph(data_dir)
    keys = {"name:keller cone", "name:edge diffraction", "wd:Q1"}
    assert [n.title for n in g.ordered(keys)] == [
        "Wave interference",
        "Edge Diffraction",
        "Keller Cone",
    ]
    # A cycle does not lose nodes.
    g.nodes["wd:Q1"].prerequisites.add("name:keller cone")
    assert len(g.ordered(keys)) == 3
