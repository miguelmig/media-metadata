import { memo } from "react";
import { humanize, moodColor, moodFamily, preciseClock, sceneColor, seconds, signed } from "../format";
import type { Scene, SceneEnvironment, SceneMood, Shot } from "../types";

interface Props {
  scenes: Scene[];
  sceneEnvs: (SceneEnvironment | undefined)[];
  sceneMoods: (SceneMood | undefined)[];
  shots: Shot[];
  sceneIdx: number;
  shotIdx: number;
  fps: number | null;
}

/** Plain-language read-out of where the playhead is: the current scene and shot. */
export const SegmentDetails = memo(function SegmentDetails({
  scenes,
  sceneEnvs,
  sceneMoods,
  shots,
  sceneIdx,
  shotIdx,
  fps,
}: Props) {
  const scene = scenes[sceneIdx];
  const env = sceneEnvs[sceneIdx];
  const mood = sceneMoods[sceneIdx];
  const shot = shots[shotIdx];
  if (!scene && !shot) return null;

  return (
    <section className="details" aria-live="polite">
      {scene && (
        <article className="details__scene" style={{ ["--scene" as string]: sceneColor(scene.idx) }}>
          <header>
            <span className="details__swatch" aria-hidden="true" />
            <span className="details__kicker">
              Scene {sceneIdx + 1} of {scenes.length}
            </span>
          </header>
          <h2>{scene.title}</h2>
          {scene.description && <p>{scene.description}</p>}
          <dl className="facts">
            <div>
              <dt>Runs</dt>
              <dd>
                {preciseClock(scene.start_s)} to {preciseClock(scene.end_s)}
              </dd>
            </div>
            <div>
              <dt>Length</dt>
              <dd>{seconds(scene.end_s - scene.start_s)}</dd>
            </div>
            <div>
              <dt>Shots</dt>
              <dd>
                {scene.first_shot + 1} to {scene.last_shot + 1}
                <span className="muted"> ({scene.last_shot - scene.first_shot + 1})</span>
              </dd>
            </div>
            {env && (
              <div title="Environment label and model confidence">
                <dt>Environment</dt>
                <dd>
                  {humanize(env.environment)}
                  <span className="muted">
                    {env.space !== "unknown" && ` · ${env.space}`} · {Math.round(env.confidence * 100)}%
                  </span>
                </dd>
              </div>
            )}
            {scene.setting && (
              <div>
                <dt>Setting</dt>
                <dd>{scene.setting}</dd>
              </div>
            )}
          </dl>
          {mood && <MoodFacts mood={mood} />}
        </article>
      )}

      {shot && (
        <article className="details__shot">
          <header>
            <span className="details__kicker">
              Shot {shotIdx + 1} of {shots.length}
            </span>
          </header>
          <dl className="facts facts--stacked">
            <div>
              <dt>Starts</dt>
              <dd>{preciseClock(shot.start_s)}</dd>
            </div>
            <div>
              <dt>Ends</dt>
              <dd>{preciseClock(shot.end_s)}</dd>
            </div>
            <div>
              <dt>Length</dt>
              <dd>{seconds(shot.end_s - shot.start_s)}</dd>
            </div>
            <div>
              <dt>Frames</dt>
              <dd>
                {shot.start_frame.toLocaleString()} to {shot.end_frame.toLocaleString()}
                {fps ? <span className="muted"> at {fps} fps</span> : null}
              </dd>
            </div>
          </dl>
          <p className="details__hint">
            Use <kbd>←</kbd> <kbd>→</kbd> to step through shots and <kbd>Shift</kbd> with an arrow to
            jump between scenes.
          </p>
        </article>
      )}
    </section>
  );
});

const ENERGY_STEPS = ["low", "medium", "high"] as const;

function MoodFacts({ mood }: { mood: SceneMood }) {
  const family = moodFamily(mood.mood);
  const energy = ENERGY_STEPS.indexOf(mood.energy) + 1;
  // Valence -1..1 drawn as a bar growing from the centre line.
  const v = Math.max(-1, Math.min(1, mood.valence));
  return (
    <div className="mood" style={{ ["--mood" as string]: moodColor(mood.mood) }}>
      <div className="mood__head">
        <span className="mood__chip">
          <i aria-hidden="true" />
          {humanize(mood.mood)}
        </span>
        {mood.secondary_mood && (
          <span className="mood__chip" style={{ ["--mood" as string]: moodColor(mood.secondary_mood) }}>
            <i aria-hidden="true" />
            {humanize(mood.secondary_mood)}
          </span>
        )}
        <span className="mood__family">
          {family.label}: {family.hint}
        </span>
      </div>

      <dl className="facts mood__facts">
        <div>
          <dt>Sentiment</dt>
          <dd>{humanize(mood.sentiment)}</dd>
        </div>
        <div>
          <dt>Valence</dt>
          <dd className="mood__valence">
            <span
              className="meter meter--valence"
              role="img"
              aria-label={`Valence ${signed(v)} on a scale from −1 to +1`}
            >
              <span
                className="meter__fill"
                style={v >= 0 ? { left: "50%", width: `${v * 50}%` } : { right: "50%", width: `${-v * 50}%` }}
              />
            </span>
            <span>{signed(v)}</span>
          </dd>
        </div>
        <div>
          <dt>Energy</dt>
          <dd className="mood__energy">
            <span className="pips" role="img" aria-label={`${mood.energy} energy`}>
              {ENERGY_STEPS.map((step, i) => (
                <span key={step} className="pip" data-on={i < energy || undefined} />
              ))}
            </span>
            {humanize(mood.energy)}
          </dd>
        </div>
      </dl>

      {mood.evidence && (
        <p className="mood__evidence">
          <span className="mood__basis">
            {mood.basis === "audio" ? "Heard" : mood.basis === "visual" ? "Seen" : "Heard and seen"}
          </span>{" "}
          {mood.evidence}
        </p>
      )}
    </div>
  );
}
