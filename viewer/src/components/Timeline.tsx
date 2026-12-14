import { memo, useMemo, useRef, useState, type MouseEvent } from "react";
import { MOOD_FAMILIES, clock, humanize, moodColor, pct, sceneColor, spanAt } from "../format";
import type { Chapter, Scene, SceneEnvironment, SceneMood, Segment, Shot } from "../types";

interface Props {
  duration: number;
  time: number;
  chapters: Chapter[];
  scenes: Scene[];
  /** Aligned with `scenes`; undefined where a scene has no (current) label. */
  sceneEnvs: (SceneEnvironment | undefined)[];
  sceneMoods: (SceneMood | undefined)[];
  shots: Shot[];
  segments: Segment[];
  shotIdx: number;
  sceneIdx: number;
  chapterIdx: number;
  onSeek: (t: number) => void;
}

const TICK_STEPS = [5, 10, 15, 30, 60, 120, 300, 600, 900, 1800];

export function Timeline(props: Props) {
  const { time, ...laneProps } = props;
  const { duration, scenes, shots, chapters, sceneEnvs, sceneMoods, onSeek } = laneProps;
  const hasEnv = sceneEnvs.some(Boolean);
  const hasMood = sceneMoods.some(Boolean);
  const trackRef = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<number | null>(null);

  const timeAt = (e: MouseEvent) => {
    const rect = trackRef.current!.getBoundingClientRect();
    return Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width)) * duration;
  };

  const hoverInfo = useMemo(() => {
    if (hover === null) return null;
    const sceneI = spanAt(scenes, hover);
    const scene = scenes[sceneI];
    const shot = spanAt(shots, hover);
    const chapter = chapters[spanAt(chapters, hover)];
    return { scene, shot, chapter, env: sceneEnvs[sceneI], mood: sceneMoods[sceneI] };
  }, [hover, scenes, shots, chapters, sceneEnvs, sceneMoods]);

  if (duration <= 0) return null;

  return (
    <section className="timeline" aria-label="Timeline">
      <div className="timeline__grid">
        <div className="timeline__labels" aria-hidden="true">
          <span className="timeline__label timeline__label--ruler" />
          {chapters.length > 0 && <span className="timeline__label timeline__label--chapters">Chapters</span>}
          {scenes.length > 0 && <span className="timeline__label timeline__label--scenes">Scenes</span>}
          {hasEnv && <span className="timeline__label timeline__label--env">Place</span>}
          {hasMood && <span className="timeline__label timeline__label--mood">Mood</span>}
          {shots.length > 0 && <span className="timeline__label timeline__label--shots">Shots</span>}
          {props.segments.length > 0 && <span className="timeline__label timeline__label--speech">Speech</span>}
        </div>

        <div
          ref={trackRef}
          className="timeline__tracks"
          onMouseMove={(e) => setHover(timeAt(e))}
          onMouseLeave={() => setHover(null)}
          onClick={(e) => onSeek(timeAt(e))}
        >
          <Lanes {...laneProps} hasEnv={hasEnv} hasMood={hasMood} />

          {hover !== null && hoverInfo && (
            <>
              <div className="timeline__hover-line" style={{ left: pct(hover, duration) }} />
              <div
                className="timeline__tooltip"
                style={{ left: pct(hover, duration) }}
                data-edge={hover / duration > 0.8 ? "end" : hover / duration < 0.2 ? "start" : undefined}
              >
                <strong>{clock(hover)}</strong>
                {hoverInfo.chapter && <span>{hoverInfo.chapter.title}</span>}
                {hoverInfo.scene && (
                  <span>
                    Scene {hoverInfo.scene.idx + 1}: {hoverInfo.scene.title}
                  </span>
                )}
                {hoverInfo.env && (
                  <span>
                    {humanize(hoverInfo.env.environment)}
                    {hoverInfo.env.space !== "unknown" && `, ${hoverInfo.env.space}`}
                  </span>
                )}
                {hoverInfo.mood && (
                  <span className="timeline__tooltip-mood">
                    <i style={{ background: moodColor(hoverInfo.mood.mood) }} aria-hidden="true" />
                    {humanize(hoverInfo.mood.mood)}
                    {hoverInfo.mood.secondary_mood && `, ${hoverInfo.mood.secondary_mood}`}
                    <span className="muted"> · {hoverInfo.mood.energy} energy</span>
                  </span>
                )}
                {hoverInfo.shot >= 0 && <span className="muted">Shot {hoverInfo.shot + 1}</span>}
              </div>
            </>
          )}
          <div className="timeline__playhead" style={{ left: pct(time, duration) }} />
        </div>
      </div>
      {hasMood && <MoodLegend />}
    </section>
  );
}

function MoodLegend() {
  return (
    <ul className="mood-legend" aria-label="Mood colours">
      <li className="mood-legend__title">Mood colours</li>
      {MOOD_FAMILIES.map((f) => (
        <li key={f.id}>
          <i style={{ background: f.color }} aria-hidden="true" />
          <strong>{f.label}</strong> <span>{f.hint}</span>
        </li>
      ))}
    </ul>
  );
}

/** Everything that only changes when the active segment does, kept out of the per-frame render. */
const Lanes = memo(function Lanes({
  duration,
  chapters,
  scenes,
  sceneEnvs,
  sceneMoods,
  hasEnv,
  hasMood,
  shots,
  segments,
  shotIdx,
  sceneIdx,
  chapterIdx,
  onSeek,
}: Omit<Props, "time"> & { hasEnv: boolean; hasMood: boolean }) {
  const ticks = useMemo(() => {
    const step = TICK_STEPS.find((s) => duration / s <= 12) ?? 3600;
    const out: number[] = [];
    for (let t = 0; t <= duration; t += step) out.push(t);
    return out;
  }, [duration]);

  // Shot -> scene colour, so the shot lane shows how shots group into scenes.
  const shotScene = useMemo(() => {
    const map = new Map<number, number>();
    for (const scene of scenes)
      for (let i = scene.first_shot; i <= scene.last_shot; i++) map.set(i, scene.idx);
    return map;
  }, [scenes]);

  const seekTo = (t: number) => (e: MouseEvent) => {
    e.stopPropagation();
    onSeek(t);
  };

  return (
    <>
      <div className="lane lane--ruler" aria-hidden="true">
        {ticks.map((t) => (
          <span key={t} className="tick" style={{ left: pct(t, duration) }}>
            {clock(t)}
          </span>
        ))}
      </div>

      {chapters.length > 0 && (
        <div className="lane lane--chapters">
          {chapters.map((c, i) => (
            <button
              type="button"
              key={c.idx}
              className="block block--chapter"
              data-active={i === chapterIdx || undefined}
              style={{ left: pct(c.start_s, duration), width: pct(c.end_s - c.start_s, duration) }}
              onClick={seekTo(c.start_s)}
              aria-label={`Chapter ${i + 1}: ${c.title}, at ${clock(c.start_s)}`}
              tabIndex={-1}
            >
              <span>{c.title}</span>
            </button>
          ))}
        </div>
      )}

      {scenes.length > 0 && (
        <div className="lane lane--scenes">
          {scenes.map((s, i) => (
            <button
              type="button"
              key={s.idx}
              className="block block--scene"
              data-active={i === sceneIdx || undefined}
              style={{
                left: pct(s.start_s, duration),
                width: pct(s.end_s - s.start_s, duration),
                background: sceneColor(s.idx),
              }}
              onClick={seekTo(s.start_s)}
              aria-label={`Scene ${i + 1}: ${s.title}, at ${clock(s.start_s)}`}
              tabIndex={-1}
            >
              <span>{i + 1}</span>
            </button>
          ))}
        </div>
      )}

      {hasEnv && (
        <div className="lane lane--env">
          {scenes.map((s, i) => {
            const env = sceneEnvs[i];
            if (!env) return null;
            const label = humanize(env.environment);
            return (
              <button
                type="button"
                key={s.idx}
                className="block block--env"
                data-active={i === sceneIdx || undefined}
                data-unknown={env.environment === "unknown" || undefined}
                style={{ left: pct(s.start_s, duration), width: pct(s.end_s - s.start_s, duration) }}
                onClick={seekTo(s.start_s)}
                aria-label={`Scene ${i + 1} place: ${label}, ${env.space}`}
                tabIndex={-1}
              >
                <span>{label}</span>
              </button>
            );
          })}
        </div>
      )}

      {hasMood && (
        <div className="lane lane--mood">
          {scenes.map((s, i) => {
            const mood = sceneMoods[i];
            if (!mood) return null;
            return (
              <button
                type="button"
                key={s.idx}
                className="block block--mood"
                data-active={i === sceneIdx || undefined}
                data-energy={mood.energy}
                style={{
                  left: pct(s.start_s, duration),
                  width: pct(s.end_s - s.start_s, duration),
                  ["--mood" as string]: moodColor(mood.mood),
                }}
                onClick={seekTo(s.start_s)}
                aria-label={`Scene ${i + 1} mood: ${mood.mood}, ${mood.sentiment}, ${mood.energy} energy`}
                tabIndex={-1}
              >
                <span>{humanize(mood.mood)}</span>
              </button>
            );
          })}
        </div>
      )}

      {shots.length > 0 && (
        <div className="lane lane--shots">
          {shots.map((s, i) => {
            const scene = shotScene.get(s.idx);
            return (
              <button
                type="button"
                key={s.idx}
                className="block block--shot"
                data-active={i === shotIdx || undefined}
                style={{
                  left: pct(s.start_s, duration),
                  width: pct(s.end_s - s.start_s, duration),
                  ["--scene" as string]: scene === undefined ? "var(--ink-2)" : sceneColor(scene),
                }}
                onClick={seekTo(s.start_s)}
                aria-label={`Shot ${i + 1} at ${clock(s.start_s)}`}
                tabIndex={-1}
              />
            );
          })}
        </div>
      )}

      {segments.length > 0 && (
        <div className="lane lane--speech" aria-hidden="true">
          {segments.map((s) => (
            <span
              key={s.idx}
              className="block block--speech"
              style={{ left: pct(s.start_s, duration), width: pct(s.end_s - s.start_s, duration) }}
            />
          ))}
        </div>
      )}
    </>
  );
});
