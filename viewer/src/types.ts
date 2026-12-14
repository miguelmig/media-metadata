export interface ContentSummary {
  content_id: string;
  title: string;
  uploader: string | null;
  duration_s: number | null;
  extractors: string[];
}

export interface Content {
  content_id: string;
  source_uri: string;
  fetcher: string | null;
  title: string | null;
  uploader: string | null;
  upload_date: string | null;
  webpage_url: string | null;
  mime_type: string | null;
  size_bytes: number | null;
  duration_s: number | null;
  has_audio: boolean;
  has_video: boolean;
  width: number | null;
  height: number | null;
  fps: number | null;
}

export interface Run {
  run_id: string;
  extractor: string;
  extractor_version: string | null;
  model: string | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  cost_usd: number | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface Span {
  idx: number;
  start_s: number;
  end_s: number;
}

export interface Shot extends Span {
  start_frame: number;
  end_frame: number;
}

export interface Scene extends Span {
  first_shot: number;
  last_shot: number;
  title: string;
  description: string | null;
  setting: string | null;
}

/** Scene-level labels. `idx` is the scene index; start/end are copied from the scene. */
export interface SceneEnvironment extends Span {
  environment: string;
  space: string;
  confidence: number;
}

export interface SceneMood extends Span {
  sentiment: "positive" | "neutral" | "negative" | "mixed";
  valence: number;
  energy: "low" | "medium" | "high";
  mood: string;
  secondary_mood: string | null;
  basis: "audio" | "visual" | "both" | null;
  evidence: string | null;
}

export interface Chapter extends Span {
  title: string;
  summary: string | null;
}

export interface Segment extends Span {
  text: string;
}

export interface Topic {
  idx: number;
  label: string;
  relevance: number;
  parent: string | null;
}

export interface Entity {
  idx: number;
  name: string;
  entity_type: string;
  mention_count: number;
  first_mention_s: number | null;
  description: string | null;
}

export type ConceptLevel = "foundational" | "intermediate" | "advanced";
export type ConceptRole = "core" | "supporting" | "mentioned";

export interface Concept {
  idx: number;
  name: string;
  kind: string;
  level: ConceptLevel;
  role: ConceptRole;
  first_s: number;
  definition: string;
  wikipedia_title: string | null;
}

/** Edge `concept -> prerequisite`. `prerequisite_idx` is null when the content doesn't cover it. */
export interface ConceptPrerequisite {
  idx: number;
  concept_idx: number;
  prerequisite: string;
  prerequisite_idx: number | null;
}

export type InsightKind =
  | "takeaway"
  | "misconception"
  | "demonstration"
  | "surprising_fact"
  | "open_question";

export interface Insight {
  idx: number;
  kind: InsightKind;
  statement: string;
  detail: string | null;
  start_s: number;
  importance: number;
}

export interface Transcript {
  model: string | null;
  language: string | null;
  language_probability: number | null;
  segment_count: number | null;
}

export interface Bundle {
  content: Content;
  runs: Run[];
  transcript: Transcript | null;
  shots: Shot[];
  scenes: Scene[];
  environments: SceneEnvironment[];
  moods: SceneMood[];
  chapters: Chapter[];
  segments: Segment[];
  topics: Topic[];
  entities: Entity[];
  concepts: Concept[];
  prerequisites: ConceptPrerequisite[];
  insights: Insight[];
  media: { url: string; mime: string | null; file_name: string } | null;
}
