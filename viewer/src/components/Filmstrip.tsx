import { memo, useEffect, useMemo, useRef } from "react";
import { preciseClock, sceneColor, seconds } from "../format";
import type { Scene, Shot } from "../types";

interface Props {
  shots: Shot[];
  scenes: Scene[];
  stills: (string | undefined)[];
  shotIdx: number;
  reducedMotion: boolean;
  aspect: string;
  onSelectShot: (idx: number) => void;
}

interface Group {
  scene: Scene | null;
  shots: Shot[];
}

/** Shot stills grouped by scene; the active shot is kept in view as the video plays. */
export const Filmstrip = memo(function Filmstrip({
  shots,
  scenes,
  stills,
  shotIdx,
  reducedMotion,
  aspect,
  onSelectShot,
}: Props) {
  const scrollerRef = useRef<HTMLDivElement>(null);

  const groups = useMemo<Group[]>(() => {
    if (scenes.length === 0) return [{ scene: null, shots }];
    const out: Group[] = [];
    const covered = new Set<number>();
    for (const scene of scenes) {
      const members = shots.filter((s) => s.idx >= scene.first_shot && s.idx <= scene.last_shot);
      for (const s of members) covered.add(s.idx);
      out.push({ scene, shots: members });
    }
    const orphans = shots.filter((s) => !covered.has(s.idx));
    if (orphans.length) out.push({ scene: null, shots: orphans });
    return out;
  }, [shots, scenes]);

  useEffect(() => {
    const scroller = scrollerRef.current;
    const el = scroller?.querySelector<HTMLElement>(`[data-shot="${shotIdx}"]`);
    if (!scroller || !el) return;
    const left = el.offsetLeft - scroller.clientWidth / 2 + el.clientWidth / 2;
    scroller.scrollTo({ left, behavior: reducedMotion ? "auto" : "smooth" });
  }, [shotIdx, reducedMotion]);

  if (shots.length === 0) return null;

  return (
    <section className="filmstrip" aria-label="Shots">
      <div className="filmstrip__scroller" ref={scrollerRef}>
        {groups.map((group, gi) => (
          <div
            key={group.scene?.idx ?? `rest-${gi}`}
            className="filmstrip__group"
            style={{
              ["--scene" as string]: group.scene ? sceneColor(group.scene.idx) : "var(--ink-2)",
            }}
          >
            <div className="filmstrip__scene" title={group.scene?.title}>
              {group.scene ? (
                <>
                  <strong>Scene {group.scene.idx + 1}</strong>
                  <span>{group.scene.title}</span>
                </>
              ) : (
                <strong>Unassigned shots</strong>
              )}
            </div>
            <div className="filmstrip__frames">
              {group.shots.map((shot) => {
                const i = shots.indexOf(shot);
                return (
                  <button
                    type="button"
                    key={shot.idx}
                    data-shot={i}
                    className="frame"
                    aria-current={i === shotIdx || undefined}
                    onClick={() => onSelectShot(i)}
                    aria-label={`Shot ${i + 1}, ${preciseClock(shot.start_s)}, ${seconds(shot.end_s - shot.start_s)}`}
                  >
                    <span className="frame__image" style={{ aspectRatio: aspect }}>
                      {stills[i] ? <img src={stills[i]} alt="" /> : <span className="frame__placeholder" />}
                    </span>
                    <span className="frame__meta">
                      <span>{i + 1}</span>
                      <span className="muted">{seconds(shot.end_s - shot.start_s)}</span>
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
});
