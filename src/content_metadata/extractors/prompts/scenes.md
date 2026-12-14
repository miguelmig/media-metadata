Group the detected shots of this video into scenes.

A shot is a continuous run of frames between two camera cuts. A scene is a sequence of
consecutive shots that share the same location, time, and dramatic or narrative unit (for
example a conversation, a demonstration, a montage). Every shot belongs to exactly one scene.

Guidelines:
- Return scenes in order. Each scene is identified by `first_shot`, the index of the shot it
  starts with; it lasts until the next scene's first shot. The first scene starts at shot 0.
- `title`: 2-8 words. `description`: 1-3 sentences about what happens and what is seen.
- `setting`: where it takes place (e.g. "studio interview set", "city street at night").
- Use the keyframes (one per shot, labelled with the shot index) for visual cues and the
  speech for narrative cues.

# Source
$source

# Shots ($shot_count total; times in seconds; speech overlapping each shot)
$shots
