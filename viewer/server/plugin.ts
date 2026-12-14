/**
 * Vite plugin that exposes the pipeline's CSV results and cached media to the viewer.
 *
 *   GET /api/contents        contents that have at least one successful run
 *   GET /api/contents/:id    everything for one content, from its latest `ok` run per extractor
 *   GET /media/:id           the cached media file (HTTP range requests supported)
 *
 * Tables are re-read on every request, so new pipeline runs show up on refresh.
 */
import crypto from "node:crypto";
import fs from "node:fs";
import fsp from "node:fs/promises";
import type { IncomingMessage, ServerResponse } from "node:http";
import path from "node:path";
import Papa from "papaparse";
import type { Plugin } from "vite";

export interface ResultsOptions {
  dataDir: string;
  cacheDir: string;
}

type Row = Record<string, string>;
type Value = string | number | boolean | null;
type Coerced = Record<string, Value>;

const NUMERIC = new Set([
  "idx", "start_s", "end_s", "start_frame", "end_frame", "first_shot", "last_shot",
  "relevance", "mention_count", "first_mention_s", "duration_s", "size_bytes", "width",
  "height", "fps", "prompt_tokens", "completion_tokens", "cost_usd", "segment_count",
  "language_probability", "confidence", "valence",
  "first_s", "importance", "concept_idx", "prerequisite_idx",
]);
const BOOLEAN = new Set(["has_audio", "has_video"]);

const LIST_TABLES = {
  shots: "shots",
  scenes: "scenes",
  chapters: "chapters",
  topics: "topics",
  entities: "entities",
  segments: "transcript_segments",
  environments: "scene_environments",
  moods: "scene_moods",
  concepts: "concepts",
  prerequisites: "concept_prerequisites",
  insights: "insights",
} as const;

const MIME: Record<string, string> = {
  ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
  ".mkv": "video/x-matroska", ".ogv": "video/ogg", ".mp3": "audio/mpeg", ".m4a": "audio/mp4",
  ".wav": "audio/wav", ".ogg": "audio/ogg", ".opus": "audio/ogg", ".flac": "audio/flac",
};

function coerce(row: Row): Coerced {
  const out: Coerced = {};
  for (const [key, raw] of Object.entries(row)) {
    if (raw === "" || raw === undefined) out[key] = null;
    else if (NUMERIC.has(key)) out[key] = Number(raw);
    else if (BOOLEAN.has(key)) out[key] = raw === "true";
    else out[key] = raw;
  }
  return out;
}

async function readTable(dataDir: string, name: string): Promise<Row[]> {
  const file = path.join(dataDir, `${name}.csv`);
  let text: string;
  try {
    text = await fsp.readFile(file, "utf8");
  } catch {
    return [];
  }
  return Papa.parse<Row>(text, { header: true, skipEmptyLines: true }).data;
}

/** Latest successful run per (content_id, extractor), keyed by `${content_id}|${extractor}`. */
function latestOkRuns(runs: Row[]): Map<string, Row> {
  const latest = new Map<string, Row>();
  for (const run of runs) {
    if (run.status !== "ok") continue;
    const key = `${run.content_id}|${run.extractor}`;
    const prev = latest.get(key);
    if (!prev || (run.finished_at ?? "") > (prev.finished_at ?? "")) latest.set(key, run);
  }
  return latest;
}

// ---------------------------------------------------------------- media lookup

const mediaIndex = new Map<string, string>(); // content_id -> absolute path

async function walk(dir: string): Promise<string[]> {
  let entries: fs.Dirent[];
  try {
    entries = await fsp.readdir(dir, { withFileTypes: true });
  } catch {
    return [];
  }
  const nested = await Promise.all(
    entries.map((e) => {
      const full = path.join(dir, e.name);
      if (e.isDirectory()) return walk(full);
      return Promise.resolve(e.isFile() && !e.name.startsWith(".") ? [full] : []);
    }),
  );
  return nested.flat();
}

function sha256(file: string): Promise<string> {
  return new Promise((resolve, reject) => {
    const hash = crypto.createHash("sha256");
    fs.createReadStream(file)
      .on("data", (chunk) => hash.update(chunk))
      .on("end", () => resolve(hash.digest("hex")))
      .on("error", reject);
  });
}

/**
 * content_id is the sha256 of the media bytes, so a cached download (or the original local
 * file) is identified by hashing candidates whose size matches.
 */
async function resolveMedia(opts: ResultsOptions, content: Row): Promise<string | null> {
  const id = content.content_id;
  const known = mediaIndex.get(id);
  if (known && fs.existsSync(known)) return known;

  const candidates = await walk(path.join(opts.cacheDir, "downloads"));
  const source = content.source_uri ?? "";
  if (source.startsWith("file://")) candidates.unshift(decodeURIComponent(new URL(source).pathname));
  else if (source.startsWith("/")) candidates.unshift(source);

  const size = Number(content.size_bytes);
  for (const file of candidates) {
    try {
      const stat = await fsp.stat(file);
      if (Number.isFinite(size) && stat.size !== size) continue;
      if ((await sha256(file)) === id) {
        mediaIndex.set(id, file);
        return file;
      }
    } catch {
      // unreadable candidate: skip
    }
  }
  return null;
}

// ---------------------------------------------------------------- handlers

function sendJson(res: ServerResponse, status: number, body: unknown) {
  res.statusCode = status;
  res.setHeader("Content-Type", "application/json; charset=utf-8");
  res.setHeader("Cache-Control", "no-store");
  res.end(JSON.stringify(body));
}

async function listContents(opts: ResultsOptions) {
  const [contents, runs] = await Promise.all([
    readTable(opts.dataDir, "contents"),
    readTable(opts.dataDir, "runs"),
  ]);
  const latest = latestOkRuns(runs);
  return contents
    .map((c) => {
      const extractors = [...latest.values()]
        .filter((r) => r.content_id === c.content_id)
        .map((r) => r.extractor)
        .sort();
      return {
        content_id: c.content_id,
        title: c.title || c.source_uri,
        uploader: c.uploader || null,
        duration_s: Number(c.duration_s) || null,
        extractors,
      };
    })
    .filter((c) => c.extractors.length > 0);
}

async function contentBundle(opts: ResultsOptions, id: string) {
  const [contents, runs] = await Promise.all([
    readTable(opts.dataDir, "contents"),
    readTable(opts.dataDir, "runs"),
  ]);
  const content = contents.find((c) => c.content_id === id);
  if (!content) return null;

  const okRuns = [...latestOkRuns(runs).values()].filter((r) => r.content_id === id);
  const runIds = new Set(okRuns.map((r) => r.run_id));
  const pick = (rows: Row[]) =>
    rows
      .filter((r) => r.content_id === id && runIds.has(r.run_id))
      .map(coerce)
      .sort((a, b) => Number(a.idx ?? 0) - Number(b.idx ?? 0));

  const tables = Object.fromEntries(
    await Promise.all(
      Object.entries(LIST_TABLES).map(async ([key, file]) => [
        key,
        pick(await readTable(opts.dataDir, file)),
      ]),
    ),
  );
  const transcript = pick(await readTable(opts.dataDir, "transcripts"))[0] ?? null;
  const media = await resolveMedia(opts, content);

  return {
    content: coerce(content),
    runs: okRuns.map(({ error: _error, ...run }) => coerce(run)),
    transcript,
    ...tables,
    media: media
      ? {
          url: `/media/${id}`,
          mime: MIME[path.extname(media).toLowerCase()] ?? content.mime_type ?? null,
          file_name: path.basename(media),
        }
      : null,
  };
}

async function serveMedia(opts: ResultsOptions, id: string, req: IncomingMessage, res: ServerResponse) {
  const contents = await readTable(opts.dataDir, "contents");
  const content = contents.find((c) => c.content_id === id);
  const file = content ? await resolveMedia(opts, content) : null;
  if (!file) return sendJson(res, 404, { error: "Media file not found in cache" });

  const { size } = await fsp.stat(file);
  res.setHeader("Content-Type", MIME[path.extname(file).toLowerCase()] ?? "application/octet-stream");
  res.setHeader("Accept-Ranges", "bytes");

  const match = /^bytes=(\d*)-(\d*)$/.exec(req.headers.range ?? "");
  if (!match) {
    res.statusCode = 200;
    res.setHeader("Content-Length", size);
    fs.createReadStream(file).pipe(res);
    return;
  }
  let start = match[1] ? Number(match[1]) : size - Number(match[2]);
  let end = match[1] && match[2] ? Number(match[2]) : size - 1;
  start = Math.max(0, start);
  end = Math.min(end, size - 1);
  if (start > end) {
    res.statusCode = 416;
    res.setHeader("Content-Range", `bytes */${size}`);
    res.end();
    return;
  }
  res.statusCode = 206;
  res.setHeader("Content-Range", `bytes ${start}-${end}/${size}`);
  res.setHeader("Content-Length", end - start + 1);
  fs.createReadStream(file, { start, end }).pipe(res);
}

function handler(opts: ResultsOptions) {
  return async (req: IncomingMessage, res: ServerResponse, next: () => void) => {
    const { pathname } = new URL(req.url ?? "/", "http://localhost");
    try {
      if (pathname === "/api/contents") return sendJson(res, 200, await listContents(opts));

      const api = /^\/api\/contents\/([0-9a-f]{64})$/.exec(pathname);
      if (api) {
        const bundle = await contentBundle(opts, api[1]);
        return bundle ? sendJson(res, 200, bundle) : sendJson(res, 404, { error: "Unknown content" });
      }

      const media = /^\/media\/([0-9a-f]{64})$/.exec(pathname);
      if (media) return await serveMedia(opts, media[1], req, res);
    } catch (err) {
      return sendJson(res, 500, { error: err instanceof Error ? err.message : String(err) });
    }
    next();
  };
}

export function resultsPlugin(opts: ResultsOptions): Plugin {
  return {
    name: "content-metadata-results",
    configureServer(server) {
      server.middlewares.use(handler(opts));
    },
    configurePreviewServer(server) {
      server.middlewares.use(handler(opts));
    },
  };
}
