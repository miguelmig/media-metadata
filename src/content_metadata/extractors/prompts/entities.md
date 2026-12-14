Extract the named entities mentioned or shown in this content.

Guidelines:
- Merge different mentions of the same entity into one item, using its canonical full name.
- `entity_type` must be one of the allowed values; use OTHER only as a last resort.
- `mention_count` is an estimate of how many times the entity is referred to.
- `first_mention_s` is the transcript time (seconds) of the first mention.
- `description` is one short sentence explaining who/what the entity is in this context.
- Skip generic nouns, the narrator's pronouns, and entities you cannot name.

# Source
$source

# Transcript (language: $language; each line starts with its time in seconds)
$transcript
