from datetime import timedelta

import yaml
from knowledge_base.export import export
from knowledge_base.render import timestamp_url
from knowledge_base.store import MetadataStore
from knowledge_base.vault import Vault, note_name

from content_metadata.storage import CsvRepository

from .conftest import T0, FakeLibrary, FakeResolver, add_content, concept


def _export(data_dir, vault, ids=("aaaa1111", "bbbb2222")):
    content_ids = vault.add_sources(list(ids))
    return export(MetadataStore(data_dir), vault, content_ids, FakeResolver(), FakeLibrary())


def _frontmatter(path):
    return yaml.safe_load(path.read_text().split("---\n")[1])


def test_timestamp_url():
    assert timestamp_url("https://www.youtube.com/watch?v=X&t=5s", 75.9) == (
        "https://www.youtube.com/watch?v=X&t=75s"
    )
    assert timestamp_url("https://youtu.be/X", 3) == "https://youtu.be/X?t=3s"
    assert (
        timestamp_url("https://cdn.example.com/a.mp4", 12) == "https://cdn.example.com/a.mp4#t=12"
    )
    assert timestamp_url("file:///videos/a.mp4", 12) is None
    assert timestamp_url(None, 12) is None


def test_note_name():
    assert note_name('Radar: how it "sees" / why?') == "Radar how it sees why"
    assert note_name("...") == "Untitled"


def test_export_writes_linked_notes(data_dir, tmp_path):
    vault = Vault(tmp_path / "vault")
    report = _export(data_dir, vault)
    assert report.sources == 2 and report.paths == 2 and not report.warnings
    root = vault.root

    source = (root / "Sources" / "Radar how it sees.md").read_text()
    assert "[▶ 0:10](https://youtu.be/BBB?t=10s)" in source  # concept timestamp link
    assert "[[Learning Path - Radar Systems]]" in source
    assert _frontmatter(root / "Sources" / "Waves 101.md")["openalex_topics"] == ["T1"]

    wave = root / "Concepts" / "Wave interference.md"
    fm = _frontmatter(wave)
    assert fm["wikidata"] == "Q1" and fm["aliases"] == ["Interference", "Wave Interference"]
    text = wave.read_text()
    assert "[[Waves 101]]" in text and "[[Radar how it sees]]" in text  # both sources
    assert "https://www.youtube.com/watch?v=AAA&t=30s" in text
    assert "## Leads to" in text and "[[Radar cross section]]" in text

    edge = (root / "Concepts" / "Edge Diffraction.md").read_text()
    assert "Related article: [Diffraction]" in edge
    assert (root / "Concepts" / "Logarithm.md").read_text().count("Assumed knowledge") == 1

    path = (root / "Paths" / "Learning Path - Radar Systems.md").read_text()
    assert "- [ ] [[Edge Diffraction]] · explained in [[Waves 101]]" in path
    assert path.count("On Keller Cone") == 1  # second edition skipped
    assert "[Review of T2](https://doi.org/T2)" in path
    assert "[[Learning Path - Wave Physics]]" in (root / "Knowledge Base.md").read_text()


def test_reexport_keeps_user_edits(data_dir, tmp_path):
    vault = Vault(tmp_path / "vault")
    _export(data_dir, vault)
    concept_path = vault.root / "Concepts" / "Wave interference.md"
    path_path = vault.root / "Paths" / "Learning Path - Wave Physics.md"

    # The user writes notes, adds a tag and a key, and ticks a concept off.
    text = concept_path.read_text()
    text = text.replace("- kb/concept\n", "- kb/concept\n- physics\n", 1)
    text = text.replace("type: concept\n", "type: concept\nrating: 5\n", 1)
    concept_path.write_text(text + "Interference is why soap bubbles shimmer.\n")
    path_path.write_text(
        path_path.read_text().replace("- [ ] [[Wave interference]]", "- [x] [[Wave interference]]")
    )

    report = _export(data_dir, vault, ids=())
    assert report.notes["created"] == 0

    text = concept_path.read_text()
    assert text.endswith("Interference is why soap bubbles shimmer.\n")
    fm = _frontmatter(concept_path)
    assert fm["rating"] == 5 and "physics" in fm["tags"] and "kb/concept" in fm["tags"]
    assert "- [x] [[Wave interference]]" in path_path.read_text()

    # A third run with nothing new changes nothing at all.
    assert set(_export(data_dir, vault, ids=()).notes) == {"unchanged"}


def test_latest_run_wins(data_dir, tmp_path):
    add_content(
        CsvRepository(data_dir),
        "aaaa1111",
        "Waves 101",
        "https://www.youtube.com/watch?v=AAA",
        [concept(0, "Superposition", "foundational")],
        [],
        finished=T0 + timedelta(days=1),
    )
    names = [c.name for c in MetadataStore(data_dir).bundle("aaaa1111").concepts]
    assert names == ["Superposition"]
