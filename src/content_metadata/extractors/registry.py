from __future__ import annotations

import importlib
import logging
from collections.abc import Iterable
from importlib.metadata import entry_points

from content_metadata.extractors.base import Extractor

log = logging.getLogger(__name__)

BUILTINS = (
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
)
ENTRY_POINT_GROUP = "content_metadata.extractors"

_REGISTRY: dict[str, type[Extractor]] = {}
_loaded = False


class UnknownExtractorError(KeyError):
    pass


def register[E: type[Extractor]](cls: E) -> E:
    existing = _REGISTRY.get(cls.name)
    if existing is not None and existing is not cls:
        raise ValueError(f"Extractor name {cls.name!r} already registered by {existing}")
    _REGISTRY[cls.name] = cls
    return cls


def _load() -> None:
    global _loaded
    if _loaded:
        return
    _loaded = True
    for mod in BUILTINS:
        importlib.import_module(f"content_metadata.extractors.{mod}")
    # Third-party packages can ship extractors via this entry-point group.
    for ep in entry_points(group=ENTRY_POINT_GROUP):
        try:
            ep.load()
        except Exception:
            log.exception("Failed to load extractor plugin %s", ep.name)


def available() -> dict[str, type[Extractor]]:
    _load()
    return dict(_REGISTRY)


def get(name: str) -> type[Extractor]:
    try:
        return available()[name]
    except KeyError:
        raise UnknownExtractorError(
            f"Unknown extractor {name!r}. Available: {', '.join(sorted(_REGISTRY))}"
        ) from None


def resolve(names: Iterable[str] | None = None) -> list[str]:
    """Selected extractors plus their dependencies, topologically sorted."""
    registry = available()
    wanted = list(names) if names is not None else list(registry)
    order: list[str] = []
    state: dict[str, str] = {}

    def visit(name: str, path: tuple[str, ...]) -> None:
        if state.get(name) == "done":
            return
        if state.get(name) == "visiting":
            raise ValueError(f"Dependency cycle: {' -> '.join((*path, name))}")
        cls = get(name)
        state[name] = "visiting"
        for dep in (*cls.requires, *cls.uses):
            visit(dep, (*path, name))
        state[name] = "done"
        order.append(name)

    for name in wanted:
        visit(name, ())
    return order
