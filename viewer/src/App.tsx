import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Filmstrip } from "./components/Filmstrip";
import { Header } from "./components/Header";
import { Player } from "./components/Player";
import { SegmentDetails } from "./components/SegmentDetails";
import { ShortcutsDialog } from "./components/ShortcutsDialog";
import { SidePanel } from "./components/SidePanel";
import { Timeline } from "./components/Timeline";
import { byScene, spanAt } from "./format";
import { usePlayback, usePrefersReducedMotion, useShotStills } from "./hooks";
import type { Bundle, ContentSummary, Span } from "./types";

async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url} returned ${res.status}`);
  return res.json() as Promise<T>;
}

export default function App() {
  const [contents, setContents] = useState<ContentSummary[] | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(
    () => new URLSearchParams(location.search).get("id"),
  );
  const [bundle, setBundle] = useState<Bundle | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showShortcuts, setShowShortcuts] = useState(false);

  useEffect(() => {
    getJson<ContentSummary[]>("/api/contents")
      .then((list) => {
        setContents(list);
        setSelectedId((id) => (id && list.some((c) => c.content_id === id) ? id : (list[0]?.content_id ?? null)));
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    setBundle(null);
    const url = new URL(location.href);
    url.searchParams.set("id", selectedId);
    history.replaceState(null, "", url);
    getJson<Bundle>(`/api/contents/${selectedId}`)
      .then(setBundle)
      .catch((e: Error) => setError(e.message));
  }, [selectedId]);

  return (
    <div className="app">
      <Header
        contents={contents ?? []}
        bundle={bundle}
        selectedId={selectedId}
        onSelect={setSelectedId}
        onShowShortcuts={() => setShowShortcuts(true)}
      />
      {error ? (
        <EmptyState title="The results couldn't be loaded">
          {error}. Check that the viewer is running from the <code>viewer/</code> folder and that{" "}
          <code>data/</code> holds the pipeline's CSV files.
        </EmptyState>
      ) : contents && contents.length === 0 ? (
        <EmptyState title="No successful runs yet">
          Run the pipeline with <code>uv run cm run &lt;uri&gt;</code>, then refresh this page.
        </EmptyState>
      ) : bundle ? (
        <Workspace
          key={bundle.content.content_id}
          bundle={bundle}
          showShortcuts={showShortcuts}
          setShowShortcuts={setShowShortcuts}
        />
      ) : (
        <div className="loading" role="status">
          Loading results
        </div>
      )}
      <ShortcutsDialog open={showShortcuts} onClose={() => setShowShortcuts(false)} />
    </div>
  );
}

function EmptyState({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="empty">
      <h2>{title}</h2>
      <p>{children}</p>
    </div>
  );
}

interface WorkspaceProps {
  bundle: Bundle;
  showShortcuts: boolean;
  setShowShortcuts: (fn: (open: boolean) => boolean) => void;
}

function Workspace({ bundle, showShortcuts, setShowShortcuts }: WorkspaceProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const playback = usePlayback(videoRef, bundle.media?.url);
  const reducedMotion = usePrefersReducedMotion();
  const { shots, scenes, chapters, segments, content } = bundle;
  const fps = content.fps ?? 25;
  const duration = playback.duration || content.duration_s || 0;
  const stills = useShotStills(bundle.media?.url, shots, content.has_video);
  const sceneEnvs = useMemo(() => byScene(scenes, bundle.environments ?? []), [scenes, bundle.environments]);
  const sceneMoods = useMemo(() => byScene(scenes, bundle.moods ?? []), [scenes, bundle.moods]);

  const t = playback.time;
  const shotIdx = spanAt(shots, t);
  const sceneIdx = spanAt(scenes, t);
  const chapterIdx = spanAt(chapters, t);
  const segmentIdx = spanAt(segments, t, true);

  const seek = useCallback(
    (to: number) => {
      const v = videoRef.current;
      if (!v) return;
      v.currentTime = Math.min(Math.max(0, to), Number.isFinite(v.duration) ? v.duration : to);
    },
    [],
  );

  // Land half a frame into a span so the decoder shows its first frame, not the previous one.
  const seekSpan = useCallback((span: Span | undefined) => span && seek(span.start_s + 0.5 / fps), [seek, fps]);

  const step = useCallback(
    (spans: Span[], delta: number) => {
      const current = spanAt(spans, videoRef.current?.currentTime ?? 0);
      const next = Math.min(spans.length - 1, Math.max(0, current + delta));
      seekSpan(spans[next]);
    },
    [seekSpan],
  );

  const togglePlay = useCallback(() => {
    const v = videoRef.current;
    if (!v) return;
    if (v.paused || v.ended) void v.play();
    else v.pause();
  }, []);

  const toggleMute = useCallback(() => {
    const v = videoRef.current;
    if (v) v.muted = !v.muted;
  }, []);

  const stepShot = useCallback((delta: number) => step(shots, delta), [step, shots]);
  const selectShot = useCallback((i: number) => seekSpan(shots[i]), [seekSpan, shots]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (target.closest("input, select, textarea, [contenteditable]")) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (showShortcuts && e.key !== "?") return;
      const v = videoRef.current;

      const actions: Record<string, () => void> = {
        " ": togglePlay,
        k: togglePlay,
        ArrowRight: () => step(e.shiftKey ? scenes : shots, 1),
        ArrowLeft: () => step(e.shiftKey ? scenes : shots, -1),
        "]": () => step(chapters, 1),
        "[": () => step(chapters, -1),
        ".": () => {
          v?.pause();
          seek((v?.currentTime ?? 0) + 1 / fps);
        },
        ",": () => {
          v?.pause();
          seek((v?.currentTime ?? 0) - 1 / fps);
        },
        l: () => seek((v?.currentTime ?? 0) + 5),
        j: () => seek((v?.currentTime ?? 0) - 5),
        m: toggleMute,
        "?": () => setShowShortcuts((open) => !open),
      };
      const action = actions[e.key.length === 1 ? e.key.toLowerCase() : e.key] ?? actions[e.key];
      if (!action) return;
      e.preventDefault();
      action();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [togglePlay, toggleMute, step, seek, shots, scenes, chapters, fps, showShortcuts, setShowShortcuts]);

  const aspect = useMemo(
    () => (content.width && content.height ? `${content.width} / ${content.height}` : "16 / 9"),
    [content.width, content.height],
  );

  return (
    <main className="workspace">
      <div className="workspace__stage">
        <Player
          bundle={bundle}
          videoRef={videoRef}
          playback={playback}
          shotIdx={shotIdx}
          sceneIdx={sceneIdx}
          onTogglePlay={togglePlay}
          onStepShot={stepShot}
          onToggleMute={toggleMute}
        />
        <SidePanel
          bundle={bundle}
          chapterIdx={chapterIdx}
          segmentIdx={segmentIdx}
          reducedMotion={reducedMotion}
          onSeek={seek}
        />
      </div>

      <div className="workspace__segments">
        <Timeline
          duration={duration}
          time={t}
          chapters={chapters}
          scenes={scenes}
          sceneEnvs={sceneEnvs}
          sceneMoods={sceneMoods}
          shots={shots}
          segments={segments}
          shotIdx={shotIdx}
          sceneIdx={sceneIdx}
          chapterIdx={chapterIdx}
          onSeek={seek}
        />
        <Filmstrip
          shots={shots}
          scenes={scenes}
          stills={stills}
          shotIdx={shotIdx}
          reducedMotion={reducedMotion}
          aspect={aspect}
          onSelectShot={selectShot}
        />
        <SegmentDetails
          scenes={scenes}
          sceneEnvs={sceneEnvs}
          sceneMoods={sceneMoods}
          shots={shots}
          sceneIdx={sceneIdx}
          shotIdx={shotIdx}
          fps={content.fps}
        />
      </div>
    </main>
  );
}
