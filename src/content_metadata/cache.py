"""Content-addressed cache of extractor outputs: ``<results>/<content_id>/<name>-<key>.json``."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from pydantic import BaseModel, ValidationError

from content_metadata.storage.tables import RunRow

log = logging.getLogger(__name__)


class CachedResult[T: BaseModel](BaseModel):
    run: RunRow
    output: T


class ResultCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, content_id: str, extractor: str, key: str) -> Path:
        return self.root / content_id / f"{extractor}-{key}.json"

    def get[T: BaseModel](
        self, content_id: str, extractor: str, key: str, output_model: type[T]
    ) -> CachedResult[T] | None:
        path = self._path(content_id, extractor, key)
        if not path.exists():
            return None
        try:
            return CachedResult[output_model].model_validate_json(path.read_bytes())  # type: ignore[valid-type]
        except (ValidationError, json.JSONDecodeError):
            log.warning("Ignoring unreadable cache entry %s", path)
            return None

    def put(self, run: RunRow, output: BaseModel) -> None:
        path = self._path(run.content_id, run.extractor, run.cache_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                {"run": run.model_dump(mode="json"), "output": output.model_dump(mode="json")}
            )
        )
        tmp.replace(path)
