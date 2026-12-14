import { useEffect, useState, type RefObject } from "react";
import type { Shot } from "./types";

export interface Playback {
  time: number;
  duration: number;
  playing: boolean;
  muted: boolean;
}

/** Mirrors the video element's clock into React state, frame-accurate while playing. */
export function usePlayback(ref: RefObject<HTMLVideoElement | null>, src: string | undefined) {
  const [state, setState] = useState<Playback>({
    time: 0,
    duration: 0,
    playing: false,
    muted: false,
  });

  useEffect(() => {
    const v = ref.current;
    if (!v) return;
    let raf = 0;
    const sync = () =>
      setState({
        time: v.currentTime,
        duration: Number.isFinite(v.duration) ? v.duration : 0,
        playing: !v.paused && !v.ended,
        muted: v.muted,
      });
    const tick = () => {
      sync();
      if (!v.paused) raf = requestAnimationFrame(tick);
    };
    const onPlay = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(tick);
    };
    const events = [
      "pause",
      "seeking",
      "seeked",
      "timeupdate",
      "loadedmetadata",
      "volumechange",
      "ended",
    ];
    for (const e of events) v.addEventListener(e, sync);
    v.addEventListener("play", onPlay);
    sync();
    return () => {
      cancelAnimationFrame(raf);
      for (const e of events) v.removeEventListener(e, sync);
      v.removeEventListener("play", onPlay);
    };
  }, [ref, src]);

  return state;
}

/**
 * Grabs one still per shot (at its midpoint) from an off-screen copy of the video.
 * Stills arrive progressively; the array is sparse until extraction completes.
 */
export function useShotStills(src: string | undefined, shots: Shot[], enabled: boolean) {
  const [stills, setStills] = useState<(string | undefined)[]>([]);

  useEffect(() => {
    setStills([]);
    if (!src || !enabled || shots.length === 0) return;
    let cancelled = false;
    const video = document.createElement("video");
    video.muted = true;
    video.preload = "auto";
    video.playsInline = true;
    video.src = src;
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d");

    const once = (event: string) =>
      new Promise<void>((resolve, reject) => {
        const ok = () => {
          video.removeEventListener("error", fail);
          resolve();
        };
        const fail = () => {
          video.removeEventListener(event, ok);
          reject(new Error("video error"));
        };
        video.addEventListener(event, ok, { once: true });
        video.addEventListener("error", fail, { once: true });
      });

    (async () => {
      try {
        await once("loadeddata");
        const width = 224;
        canvas.width = width;
        canvas.height = Math.round((width * video.videoHeight) / Math.max(1, video.videoWidth));
        const batch: (string | undefined)[] = [];
        for (let i = 0; i < shots.length && !cancelled; i++) {
          const shot = shots[i];
          const seeked = once("seeked");
          video.currentTime = shot.start_s + (shot.end_s - shot.start_s) / 2;
          await seeked;
          if (cancelled || !ctx) break;
          ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
          batch[i] = canvas.toDataURL("image/jpeg", 0.72);
          // Publish in small batches to keep re-renders cheap.
          if (i % 4 === 3 || i === shots.length - 1) setStills([...batch]);
        }
      } catch {
        // Stills are a nice-to-have; the filmstrip falls back to numbered frames.
      }
    })();

    return () => {
      cancelled = true;
      video.pause();
      video.src = "";
    };
  }, [src, shots, enabled]);

  return stills;
}

export function usePrefersReducedMotion() {
  const query = "(prefers-reduced-motion: reduce)";
  const [reduced, setReduced] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const mql = window.matchMedia(query);
    const on = () => setReduced(mql.matches);
    mql.addEventListener("change", on);
    return () => mql.removeEventListener("change", on);
  }, []);
  return reduced;
}
