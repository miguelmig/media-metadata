import { useState, type RefObject } from "react";
import { clock } from "../format";
import type { Playback } from "../hooks";
import type { Bundle } from "../types";

interface Props {
  bundle: Bundle;
  videoRef: RefObject<HTMLVideoElement | null>;
  playback: Playback;
  shotIdx: number;
  sceneIdx: number;
  onTogglePlay: () => void;
  onStepShot: (delta: number) => void;
  onToggleMute: () => void;
}

export function Player({
  bundle,
  videoRef,
  playback,
  shotIdx,
  sceneIdx,
  onTogglePlay,
  onStepShot,
  onToggleMute,
}: Props) {
  const [error, setError] = useState<string | null>(null);
  const { content, media, shots, scenes } = bundle;
  const aspect = content.width && content.height ? `${content.width} / ${content.height}` : "16 / 9";
  const duration = playback.duration || content.duration_s || 0;

  const unsupported =
    media?.mime && document.createElement("video").canPlayType(media.mime) === ""
      ? `This browser can't play ${media.file_name}. Try Firefox, or convert it to MP4.`
      : null;
  const message = !media
    ? "The media file isn't in the local cache. Run the pipeline on this URI again to download it."
    : (unsupported ?? error);

  return (
    <section className="player" aria-label="Video player">
      <div className="player__screen" style={{ aspectRatio: aspect }}>
        {media && (
          <video
            ref={videoRef}
            src={media.url}
            preload="auto"
            playsInline
            onClick={onTogglePlay}
            onError={() => setError("The video couldn't be loaded. Check that the dev server is running.")}
          />
        )}
        {!content.has_video && media && !message && (
          <div className="player__audio-only">Audio only</div>
        )}
        {message && <div className="player__message">{message}</div>}

        {shotIdx >= 0 && (
          <div className="player__slate" aria-hidden="true">
            {sceneIdx >= 0 && <span>Scene {sceneIdx + 1}</span>}
            <span key={shotIdx} className="player__slate-shot">
              Shot {shotIdx + 1}
              <small> / {shots.length}</small>
            </span>
          </div>
        )}
      </div>

      <div className="player__bar">
        <button
          type="button"
          className="icon-button icon-button--primary"
          onClick={onTogglePlay}
          aria-label={playback.playing ? "Pause" : "Play"}
          title={playback.playing ? "Pause (Space)" : "Play (Space)"}
        >
          {playback.playing ? <PauseIcon /> : <PlayIcon />}
        </button>
        <span className="player__time">
          {clock(playback.time)} <span className="muted">/ {clock(duration)}</span>
        </span>

        <div className="player__step">
          <button
            type="button"
            className="icon-button"
            onClick={() => onStepShot(-1)}
            disabled={shots.length === 0}
            aria-label="Previous shot"
            title="Previous shot (←)"
          >
            <StepIcon direction="back" />
          </button>
          <span className="player__step-label">
            {shots.length ? `Shot ${Math.max(shotIdx, 0) + 1} of ${shots.length}` : "No shots"}
            {scenes.length > 0 && sceneIdx >= 0 && (
              <span className="muted"> in scene {sceneIdx + 1}</span>
            )}
          </span>
          <button
            type="button"
            className="icon-button"
            onClick={() => onStepShot(1)}
            disabled={shots.length === 0}
            aria-label="Next shot"
            title="Next shot (→)"
          >
            <StepIcon direction="forward" />
          </button>
        </div>

        <button
          type="button"
          className="icon-button"
          onClick={onToggleMute}
          aria-label={playback.muted ? "Unmute" : "Mute"}
          title={playback.muted ? "Unmute (M)" : "Mute (M)"}
        >
          <SpeakerIcon muted={playback.muted} />
        </button>
      </div>
    </section>
  );
}

const PlayIcon = () => (
  <svg viewBox="0 0 20 20" aria-hidden="true">
    <path d="M6 4.2v11.6a.6.6 0 0 0 .9.5l9.2-5.8a.6.6 0 0 0 0-1L6.9 3.7a.6.6 0 0 0-.9.5Z" />
  </svg>
);

const PauseIcon = () => (
  <svg viewBox="0 0 20 20" aria-hidden="true">
    <rect x="5" y="4" width="3.6" height="12" rx="1" />
    <rect x="11.4" y="4" width="3.6" height="12" rx="1" />
  </svg>
);

const StepIcon = ({ direction }: { direction: "back" | "forward" }) => (
  <svg
    viewBox="0 0 20 20"
    aria-hidden="true"
    style={direction === "back" ? { transform: "scaleX(-1)" } : undefined}
  >
    <path d="M4.5 4.8v10.4a.6.6 0 0 0 .9.5l7.6-5.2a.6.6 0 0 0 0-1L5.4 4.3a.6.6 0 0 0-.9.5Z" />
    <rect x="13.8" y="4.2" width="2.2" height="11.6" rx=".8" />
  </svg>
);

const SpeakerIcon = ({ muted }: { muted: boolean }) => (
  <svg viewBox="0 0 20 20" aria-hidden="true">
    <path d="M3.5 7.5h3l4-3.3v11.6l-4-3.3h-3z" />
    {muted ? (
      <path d="m13 7.5 4.5 5m0-5-4.5 5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    ) : (
      <path d="M13.2 6.8a4.4 4.4 0 0 1 0 6.4M15.3 4.8a7.2 7.2 0 0 1 0 10.4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    )}
  </svg>
);
