Rate the mood and sentiment of each scene of this video.

Mood is the emotional tone a viewer would perceive. For each scene you get its transcript below,
and further down, under "## Scene i", its keyframes and audio excerpts. Listen to the audio: it
is the main evidence.
- Voice: pitch and pitch movement, loudness, pace, pauses, laughter, sighs, trembling, emphasis.
- Music: tempo, key and intensity of any score or jingle.
- Other sound: applause, crowd, silence, ambience.
- Keyframes: facial expressions, body language, lighting, colour.
The transcript tells you what is said; the audio tells you how. When they disagree (sarcasm, a
light-hearted tone on a grim topic, a nervous laugh), the way it sounds decides the mood.

Mood is not whether the topic is good or bad news in the abstract: a calm, upbeat discussion of
a hard topic is `mixed` or `positive`, not `negative`.

Allowed `moods` values: `calm`, `cheerful`, `humorous`, `excited`, `inspiring`, `tender`,
`nostalgic`, `reflective`, `serious`, `tense`, `suspenseful`, `anxious`, `sad`, `angry`, `somber`,
`neutral`.

Guidelines:
- Return exactly one entry per scene, with `scene` set to the scene index (0 to $scene_count - 1).
- `sentiment`: overall polarity: `positive`, `neutral`, `negative`, or `mixed` (clearly both).
- `valence`: -1.0 (very negative) to 1.0 (very positive); 0.0 is neutral. Keep it consistent
  with `sentiment`.
- `energy`: `low` (quiet, slow), `medium`, or `high` (loud, fast, animated). Judge it by ear.
- `moods`: 1-3 labels, dominant first. Use `neutral` alone only when the delivery itself is
  flat and informational.
- `basis`: `audio` if what you heard decided the labels, `visual` if the keyframes did, `both`
  if both mattered. Speech content counts as audio.
- `evidence`: up to 15 words naming the concrete cues (e.g. "warm laughter, relaxed pace, soft
  piano under the voices").
- Long scenes are sampled: each audio excerpt is labelled with its time range.
- Rate scenes against each other: if the whole video is mild, still reflect the differences
  between scenes.

# Source
$source

# Scenes ($scene_count total; times in seconds)
$scenes
