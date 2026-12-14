# content-metadata

Generate structured metadata for audio and video. Input is a URI: YouTube (or any site
yt-dlp supports), a direct `http(s)://` media link, or `file://` / a local path.

| Extractor    | How                                         | Needs              |
|--------------|---------------------------------------------|--------------------|
| `transcript` | faster-whisper, local CPU (int8, batched)   | audio              |
| `shots`      | PySceneDetect `AdaptiveDetector`, local     | video              |
| `topics`     | Gemini via LiteLLM, structured output       | transcript         |
| `entities`   | Gemini                                      | transcript         |
| `chapters`   | Gemini, timestamps snapped to segments      | transcript         |
| `scenes`     | Gemini groups shots, using keyframes + speech | shots (+transcript) |
| `environment`| Gemini labels each scene's recording space (`studio`, `street`, `warehouse`, ...) | scenes |
| `mood`       | Gemini rates each scene: sentiment, valence, energy, mood labels | scenes (+transcript) |
| `concepts`   | Gemini: ideas taught (kind, level, role, definition, Wikipedia title) and their prerequisite links | transcript |
| `insights`   | Gemini: takeaways, corrected misconceptions, demonstrations, surprising facts, open questions | transcript |

## Setup

```bash
uv sync
cp .env.example .env   # add GEMINI_API_KEY
```

System requirements: a working `ffmpeg` on PATH (yt-dlp uses it to merge YouTube video and
audio streams). For YouTube, yt-dlp also needs a JS runtime: deno, node or bun.

## Usage

```bash
uv run cm run "https://www.youtube.com/watch?v=..."             # all extractors
uv run cm run ./talk.mp3 file:///videos/a.mp4 -e topics,chapters  # deps added automatically
uv run cm run <uri> --force                                       # ignore cached results
uv run cm extractors                                              # list extractors
```

Results land in `data/*.csv`. Downloads, transcripts and LLM outputs are cached in `.cache/`,
keyed by content hash and extractor settings, so re-runs only do new work.

## Architecture

```
URI ─► sources/ (fetcher) ─► media/probe ─► pipeline: extractor DAG ─► storage/ (CSV)
                                               │
                     transcript ─┬─► topics, entities, chapters, concepts, insights
                     shots ──────┴─► scenes ─► environment, mood
```

- `sources/`: `FileFetcher`, `YtDlpFetcher` (any non-generic yt-dlp extractor),
  `HttpFetcher` (fallback for direct links). The first fetcher that can handle the URI wins.
- `extractors/`: one module per metadata type. Extractors declare `requires` (hard deps) and
  `uses` (optional deps). The pipeline runs them concurrently in dependency order. Local
  extractors run in threads and LLM extractors run async.
- `llm/`: thin LiteLLM wrapper. Pydantic model as `response_format`, with `reasoning_effort`
  mapped to Gemini's `thinkingLevel`.
- `storage/`: `Repository` protocol. `CsvRepository` today, and a SQL implementation can
  replace it.
- `cache.py`: content-addressed results cache.

## Data model

Every CSV is a normalized table, ready to become a relational schema:

- `contents` (PK `content_id` = sha256 of the media bytes): source and technical info
- `runs` (PK `run_id`): one row per extractor execution, with version, cache key, model,
  tokens, cost, status and error. It is written after its data rows, so it doubles as a
  commit marker.
- `transcripts`, `transcript_segments`, `shots`, `scenes`, `chapters`, `topics`, `entities`,
  `scene_environments`, `scene_moods`, `concepts`, `concept_prerequisites`, `insights`: each has `content_id` + `run_id` FKs, and list rows have
  PK `(run_id, idx)`. In the scene-level tables `idx` is the scene index, and `start_s`/`end_s`
  are copied from the scene so rows can also be joined by time.

Re-running with a changed prompt, model or settings creates a new `run_id`, so history is
preserved. To get the latest results, take the most recent `ok` run per
`(content_id, extractor)`.

`concept_prerequisites` holds one row per edge, `concept -> prerequisite`. `concept_idx` and
`prerequisite_idx` point at `concepts.idx` in the same run. `prerequisite_idx` is empty when the
prerequisite is assumed knowledge that the content does not cover.

Applications built on this data (such as the knowledge-base exporter) live in
[`projects/`](projects/), outside the `cm` CLI.

## Adding an extractor

Create `src/content_metadata/extractors/<name>.py` and add its name to `BUILTINS` in
`extractors/registry.py`. External packages can instead register via the
`content_metadata.extractors` entry-point group.

```python
@register
class SentimentExtractor(LLMExtractor[SentimentResponse, SentimentResponse]):
    name = "sentiment"
    version = "1"  # bump when prompt/schema/logic changes
    output_model = response_model = SentimentResponse
    prompt_file = "sentiment.md"  # in extractors/prompts/, $vars via string.Template
    tables = (SentimentRow,)  # TableRow subclasses: flat columns + content_id/run_id
    requires = ("transcript",)

    def prompt_vars(self, ctx): ...
    def postprocess(self, response, ctx):
        return response

    def to_rows(self, output, content_id, run_id): ...
```

For local or non-LLM work, subclass `LocalExtractor` and implement `run_sync`.

## Development

```bash
uv run pytest        # offline: synthetic video, fake LLM, stubbed Whisper
uv run ruff check . && uv run ruff format .
uv run pyright
```
