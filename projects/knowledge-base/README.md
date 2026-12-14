# knowledge-base

Turns `content-metadata` output into Markdown notes for a Second Brain (an Obsidian-style
vault): one note per source, one per concept, and learning paths with levels and next steps.
Every timestamp links back into the video.

```bash
uv sync --all-packages                                  # from the repo root: core + projects
uv run cm run <uri> -e concepts,insights,chapters,topics,entities
uv run kb list                                          # what is ready to export
uv run kb export "Stealth" --vault ~/Notes/KB           # content_id prefix, URL or title
uv run kb export --vault ~/Notes/KB                     # refresh everything already in it
uv run kb export --all --vault ~/Notes/KB               # every content with concepts/insights
```

## What it writes

```
<vault>/
  Knowledge Base.md                 index: paths, sources, concept counts per level
  Sources/<title>.md                classification, insights, concepts, chapters, mentions
  Concepts/<concept>.md             definitions per source, prerequisites, "leads to", paths
  Paths/Learning Path - <topic>.md  0 before you start → foundational → intermediate → advanced
                                    → next steps (reviews, key works, open questions)
  .kb/manifest.json                 which contents belong to this vault
```

Each export rebuilds the notes for **all** contents in the manifest, so a new video also
updates the concept and path notes it shares with earlier ones.

## Where each piece comes from

| Piece | Source |
|---|---|
| Concepts, levels, prerequisites, definitions | core `concepts` extractor |
| Takeaways, misconceptions, demos, open questions | core `insights` extractor |
| Chapters, topics, entities, video URL | core `chapters`, `topics`, `entities`, `contents` |
| **Concept identity**: the same note across videos, canonical name, aliases, Wikipedia link | **Wikidata**, via the Wikipedia API |
| **Classification**: domain › field › subfield › topic, and one learning path per primary topic | **OpenAlex Topics** |
| **Next steps**: most-cited reviews in the topic, key works on the hardest concepts | **OpenAlex Works** |

Nothing in "next steps" is generated text: every reference is a real, cited work.

Rules worth knowing:

- **Identity is only claimed on an exact match.** The Wikidata label, an alias or the
  Wikipedia title must equal the concept name. If the extractor's Wikipedia title names
  something broader ("Edge Diffraction" → "Diffraction"), the note links it as a *related
  article*, and the two concepts stay separate.
- **The effective level** is the highest of the concept's own level and the levels of the
  prerequisites it needs, so a path never puts a concept before what it builds on. Within a
  level, concepts are in prerequisite order, then in order of appearance.
- **"Before you start"** lists what a path's concepts need but its sources don't explain. That
  can be assumed knowledge, or a concept explained in another path, which is linked.
- **"Go deeper" works** are searched by phrase within the source's OpenAlex topics, since a
  phrase alone matches unrelated fields.

## Your edits are safe

kb owns the region between `<!-- kb:start -->` and `<!-- kb:end -->`, the frontmatter keys it
writes, and tags under `kb/`. Everything else is yours: the `## My notes` section, your own
frontmatter keys and tags. Ticked checkboxes in learning paths survive regeneration too. Delete
the markers and kb stops touching that note's body. A re-export with nothing new rewrites
nothing.

## Network and configuration

Wikidata, Wikipedia and OpenAlex responses are cached under `<CM_CACHE_DIR>/knowledge-base`,
so re-exports are offline in practice. Concept lookups are batched (50 titles per request),
because Wikimedia rate-limits bursts of small requests.

| Env var | Purpose |
|---|---|
| `CM_DATA_DIR`, `CM_CACHE_DIR` | shared with the core (`--data` overrides the first) |
| `KB_USER_AGENT` | Wikimedia asks for contact details, e.g. `my-kb/0.1 (https://example.org; me@example.org)`. Anonymous clients are throttled harder. |
| `OPENALEX_API_KEY` | without one, OpenAlex gives a small daily budget shared per IP |

`kb export --offline` skips all three services. You still get notes, but without identity
merging, learning paths or reading lists.

## Development

```bash
uv run pytest projects/knowledge-base/tests    # offline: fake Wikidata/OpenAlex
```
