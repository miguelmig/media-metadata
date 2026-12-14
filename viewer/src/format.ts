import type { Scene, Span } from "./types";

/** 83.4 -> "1:23", 3723 -> "1:02:03". */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = String(s % 60).padStart(2, "0");
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
}

/** Clock with tenths, for shot boundaries: "1:23.4". */
export function preciseClock(seconds: number): string {
  const tenths = Math.floor((Math.max(0, seconds) % 1) * 10);
  return `${clock(seconds)}.${tenths}`;
}

export function seconds(value: number): string {
  return value < 10 ? `${value.toFixed(1)} s` : `${Math.round(value)} s`;
}

export function longDuration(value: number): string {
  const m = Math.floor(value / 60);
  const s = Math.round(value % 60);
  return m > 0 ? `${m} min ${s} s` : `${s} s`;
}

/** "20250717" -> "17 July 2025". */
export function uploadDate(value: string | null): string | null {
  if (!value || !/^\d{8}$/.test(value)) return value;
  const d = new Date(Date.UTC(+value.slice(0, 4), +value.slice(4, 6) - 1, +value.slice(6, 8)));
  return d.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}

export function usd(value: number): string {
  return value < 0.01 ? `$${value.toFixed(4)}` : `$${value.toFixed(2)}`;
}

export function compact(value: number): string {
  return new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(
    value,
  );
}

/** Index of the span containing `t` (last span whose start <= t), or -1. Spans are sorted. */
export function spanAt<T extends Span>(spans: T[], t: number, strict = false): number {
  let lo = 0;
  let hi = spans.length - 1;
  let found = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (spans[mid].start_s <= t) {
      found = mid;
      lo = mid + 1;
    } else hi = mid - 1;
  }
  if (found >= 0 && strict && t >= spans[found].end_s) return -1;
  return found;
}

export const pct = (t: number, total: number) =>
  `${(total > 0 ? (t / total) * 100 : 0).toFixed(4)}%`;

/** Muted, distinguishable hues for scenes; cycled by scene index. All pass 4.5:1 with white. */
export const SCENE_COLORS = [
  "#2F6F7E",
  "#8A5E17",
  "#7A4A7F",
  "#4F6E3B",
  "#3F5FA0",
  "#A04652",
  "#2B6F5A",
  "#655A8A",
];
export const sceneColor = (idx: number) => SCENE_COLORS[idx % SCENE_COLORS.length];

/**
 * Scene-level rows (environment, mood) lined up with `scenes`. A row only counts if it was
 * computed from the same scene boundaries: after a scenes re-run, stale labels are dropped
 * rather than shown on the wrong scene.
 */
export function byScene<T extends Span>(scenes: Scene[], rows: T[]): (T | undefined)[] {
  const byIdx = new Map(rows.map((r) => [r.idx, r]));
  return scenes.map((s) => {
    const r = byIdx.get(s.idx);
    return r && Math.abs(r.start_s - s.start_s) < 0.05 && Math.abs(r.end_s - s.end_s) < 0.05
      ? r
      : undefined;
  });
}

/** "urban_outdoor" -> "Urban outdoor". */
export function humanize(value: string): string {
  const s = value.replace(/_/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/**
 * Moods are coloured by quadrant of the valence/energy (circumplex) model, not one hue per
 * label: 16 hues can't be told apart, four can. The four hues pass the colour-vision-deficiency
 * and normal-vision separation checks as a set; yellow and aqua are under 3:1 on the light
 * surface, so a mood colour is always shown next to its name, never alone.
 */
export type MoodFamily = "bright" | "calm" | "neutral" | "tense" | "low";

export const MOOD_FAMILIES: { id: MoodFamily; label: string; hint: string; color: string }[] = [
  { id: "bright", label: "Bright", hint: "positive, energetic", color: "#f2a600" },
  { id: "calm", label: "Calm", hint: "positive, gentle", color: "#00b894" },
  { id: "neutral", label: "Neutral", hint: "flat or matter-of-fact", color: "#9aa3b2" },
  { id: "tense", label: "Tense", hint: "negative, energetic", color: "#ec4647" },
  { id: "low", label: "Low", hint: "negative, subdued", color: "#257de0" },
];

const FAMILY_OF: Record<string, MoodFamily> = {
  cheerful: "bright",
  humorous: "bright",
  excited: "bright",
  inspiring: "bright",
  calm: "calm",
  tender: "calm",
  nostalgic: "calm",
  reflective: "calm",
  neutral: "neutral",
  serious: "neutral",
  tense: "tense",
  suspenseful: "tense",
  anxious: "tense",
  angry: "tense",
  sad: "low",
  somber: "low",
};

export function moodFamily(mood: string) {
  const id = FAMILY_OF[mood] ?? "neutral";
  return MOOD_FAMILIES.find((f) => f.id === id)!;
}

export const moodColor = (mood: string) => moodFamily(mood).color;

/** 0.6 -> "+0.60", -0.35 -> "−0.35". */
export function signed(value: number): string {
  if (Math.abs(value) < 0.005) return "0.00";
  return `${value > 0 ? "+" : "\u2212"}${Math.abs(value).toFixed(2)}`;
}
