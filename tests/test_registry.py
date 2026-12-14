import pytest

from content_metadata import extractors as registry
from content_metadata.extractors.registry import UnknownExtractorError


def test_builtins_registered():
    assert set(registry.available()) >= {
        "transcript",
        "shots",
        "topics",
        "entities",
        "chapters",
        "scenes",
        "environment",
        "mood",
        "concepts",
        "insights",
    }


def test_resolve_adds_dependencies_in_order():
    assert registry.resolve(["scenes"]) == ["shots", "transcript", "scenes"]
    assert registry.resolve(["mood"]) == ["shots", "transcript", "scenes", "mood"]
    order = registry.resolve(["topics", "chapters"])
    assert order.index("transcript") < order.index("topics")
    assert order.count("transcript") == 1


def test_resolve_unknown():
    with pytest.raises(UnknownExtractorError):
        registry.resolve(["nope"])


def test_cache_key_changes_with_settings(settings):
    cls = registry.get("topics")
    a = cls(settings).cache_key()
    b = cls(settings.model_copy(update={"llm_reasoning_effort": "high"})).cache_key()
    assert a != b
