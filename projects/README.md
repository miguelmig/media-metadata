# Side projects

Applications built on top of `content-metadata`. Each one lives in its own folder, has its own
`pyproject.toml` and entry point, and is **not** part of the `cm` CLI.

Projects are [uv workspace](https://docs.astral.sh/uv/concepts/projects/workspaces/) members
(`projects/*`), so they share the root `uv.lock` and venv. Install everything with
`uv sync --all-packages` (plain `uv sync` installs only the core), and run a project's tests
with `uv run pytest projects/<name>/tests`.

Ground rules:

- **Read-only consumers.** A side project reads what the core produced (`data/*.csv`, or the
  SQL store later) and never writes to it. If it needs new metadata, add an extractor to the core
  instead, so every project can reuse it.
- **Depend on the core as a library**, for the row models in
  `content_metadata.storage.tables` and the extractor modules, rather than hard-coding CSV
  column names.
- **Latest results only:** take the most recent `ok` run per `(content_id, extractor)` from
  `runs.csv`, as the core README describes.

| Project | What it does | Status |
|---|---|---|
| [`knowledge-base/`](knowledge-base/) | Turns metadata into Markdown notes for a Second Brain: insights, concepts and leveled learning paths (`kb`) | working |
