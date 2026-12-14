"""Writing notes into the vault without clobbering what the user wrote.

Each note has two owners:

- **kb** owns the frontmatter keys it writes, tags under ``kb/``, and the region between
  ``<!-- kb:start -->`` and ``<!-- kb:end -->``. These are regenerated on every export.
- **You** own everything else: other frontmatter keys and tags, and any text outside the
  region (new notes get an empty "My notes" section for that). Delete the markers and kb
  stops touching the body of that note.

Ticked checkboxes (``- [x] [[Concept]]``) in the region survive regeneration.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

START, END = "<!-- kb:start -->", "<!-- kb:end -->"
KB_TAG_PREFIX = "kb/"
_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n?", re.DOTALL)
_CHECKED = re.compile(r"^\s*- \[[xX]\] \[\[([^\]|]+)")
_UNSAFE = re.compile(r'[\\/:*?"<>|#^\[\]]+')


def note_name(title: str, max_len: int = 120) -> str:
    """A filename-safe note name (also safe inside a ``[[wikilink]]``)."""
    name = _UNSAFE.sub(" ", title)
    name = re.sub(r"\s+", " ", name).strip(" .")
    return name[:max_len].rstrip() or "Untitled"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-")


@dataclass
class Note:
    folder: str
    name: str
    frontmatter: dict[str, Any]
    body: str  # the kb-owned region, without markers
    user_section: str = "## My notes\n\n"

    @property
    def relpath(self) -> Path:
        return Path(self.folder) / f"{self.name}.md"


class Vault:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.manifest_path = root / ".kb" / "manifest.json"

    # -- manifest: which contents are part of the knowledge base ---------------
    def manifest(self) -> dict[str, Any]:
        if self.manifest_path.exists():
            return json.loads(self.manifest_path.read_text(encoding="utf-8"))
        return {"version": 1, "sources": {}}

    def add_sources(self, content_ids: list[str]) -> list[str]:
        manifest = self.manifest()
        now = datetime.now(UTC).isoformat(timespec="seconds")
        for cid in content_ids:
            manifest["sources"].setdefault(cid, {"added_at": now})
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self.manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return list(manifest["sources"])

    # -- notes -----------------------------------------------------------------
    def checked(self, folder: str, name: str) -> set[str]:
        """Wikilink targets ticked off in the note's kb region."""
        path = self.root / folder / f"{name}.md"
        if not path.exists():
            return set()
        region = _region(path.read_text(encoding="utf-8")) or ""
        return {m.group(1).strip() for line in region.splitlines() if (m := _CHECKED.match(line))}

    def write(self, note: Note) -> str:
        """Create or update ``note``. Returns "created", "updated" or "unchanged"."""
        path = self.root / note.relpath
        region = f"{START}\n{note.body.strip()}\n{END}"
        if not path.exists():
            text = _dump(note.frontmatter) + f"{region}\n\n{note.user_section}"
            status = "created"
        else:
            old = path.read_text(encoding="utf-8")
            fm, rest = _split(old)
            merged = _merge_frontmatter(fm, note.frontmatter)
            if START in rest and END in rest:
                before, _, tail = rest.partition(START)
                _, _, after = tail.partition(END)
                rest = f"{before}{region}{after}"
            text = _dump(merged) + rest
            status = "unchanged" if text == old else "updated"
        if status != "unchanged":
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return status


def _region(text: str) -> str | None:
    if START not in text or END not in text:
        return None
    return text.partition(START)[2].partition(END)[0]


def _split(text: str) -> tuple[dict[str, Any], str]:
    if m := _FRONTMATTER.match(text):
        try:
            data = yaml.safe_load(m.group(1)) or {}
        except yaml.YAMLError:
            data = {}
        return (data if isinstance(data, dict) else {}), text[m.end() :].lstrip("\n")
    return {}, text.lstrip("\n")


def _merge_frontmatter(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    merged = {**old, **new}
    user_tags = [t for t in _as_list(old.get("tags")) if not str(t).startswith(KB_TAG_PREFIX)]
    merged["tags"] = list(dict.fromkeys([*user_tags, *_as_list(new.get("tags"))]))
    return merged


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _dump(frontmatter: dict[str, Any]) -> str:
    body = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True, width=1000)
    return f"---\n{body}---\n\n"
