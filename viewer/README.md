# Content metadata viewer

A standalone React app for reviewing pipeline results with stakeholders. It plays the
media next to its extracted metadata: chapters, scenes, shots, transcript, topics,
entities, each scene's environment and mood, and run cost.

It's isolated from the Python package. It only reads the pipeline's outputs from disk:

- `../data/*.csv`: results. Only the **latest `ok` run** per content and extractor is shown,
  and failed runs are ignored.
- `../.cache/downloads/`: media. Files are matched to a content by SHA-256, which is how
  `content_id` is derived. Nothing is copied or uploaded.

## Run

```bash
cd viewer
npm install
npm run dev            # http://localhost:5173
```

To point it at results somewhere else:

```bash
CM_DATA_DIR=/path/to/data CM_CACHE_DIR=/path/to/.cache npm run dev
```

`npm run build && npm run preview` serves a production build, with the same data endpoints.

## Keyboard

| Keys            | Action                         |
|-----------------|--------------------------------|
| Space or K      | Play or pause                  |
| ← / →           | Previous or next shot          |
| Shift + ← / →   | Previous or next scene         |
| [ / ]           | Previous or next chapter       |
| , / .           | Step back or forward one frame |
| J / L           | Back or forward 5 seconds      |
| M               | Mute                           |
| ?               | Show shortcuts                 |

## Environment and mood

When the `environment` and `mood` extractors have run, the timeline gets two lanes under
Scenes:

- **Place**: each scene's recording environment (Studio, Street, Warehouse, ...).
- **Mood**: each scene's main mood. The colour shows its quadrant of the valence/energy
  model: Bright (positive, energetic), Calm (positive, gentle), Neutral, Tense (negative,
  energetic) or Low (negative, subdued). The bar along the bottom is thicker the higher the
  energy. A legend sits under the timeline, and each block shows the mood's name, because
  some of the colours are too light to stand alone.

The scene card below the filmstrip adds the environment with its confidence, both mood
labels, sentiment, a valence meter (−1 to +1), energy, and the cues the model heard or saw.

Labels only show if they were computed from the scenes currently displayed. If `scenes` is
re-run with different boundaries, the old labels are hidden until `environment` and `mood`
run again.

## Insights and concepts

When the `insights` and `concepts` extractors have run, two learning tabs appear in the side
panel, after a divider:

- **Insights**: takeaways, misconceptions corrected, demonstrations, surprising facts and open
  questions, grouped by kind and in time order. "Key" marks importance of 0.85 or more. Select
  one to jump to that moment.
- **Concepts**: ideas in order of appearance, filterable by level. Each shows its level,
  kind and definition. **Needs** lists its prerequisites, and **Leads to** the concepts that
  build on it. Select a chip to jump to that concept. Dashed chips are prerequisites the
  content assumes but doesn't explain.

They show only what the core extractors wrote to `../data`. The Wikidata and OpenAlex
enrichment from `projects/knowledge-base` stays in its vault. The code lives in
`src/components/learning/` with its own stylesheet, apart from the core viewer.

## How it works

`server/plugin.ts` is a Vite plugin that adds three endpoints to the dev and preview servers:

- `GET /api/contents`: contents with at least one successful run
- `GET /api/contents/:id`: one content's results, from its latest `ok` runs
- `GET /media/:id`: the cached media file, with HTTP range support for seeking

CSVs are re-read on each request, so refreshing the page picks up new pipeline runs.
The filmstrip's shot stills are captured in the browser from the video itself, at each
shot's midpoint.

Browser support follows the media: MP4/H.264 plays everywhere, but Ogg Theora (`.ogv`)
needs Firefox.
