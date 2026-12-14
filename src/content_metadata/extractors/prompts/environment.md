Classify the physical environment each scene of this video was recorded in.

The environment is the kind of space the camera is in, not what is being talked about: a studio
interview about a factory is `studio`. It is also not the format: a podcast is usually `studio`
or `home`, a lecture `classroom` or `stage`.

Allowed `environment` values:
- `studio`: purpose-built recording, broadcast or podcast set
- `office`: workplace desk, meeting room, co-working space
- `home`: living room, kitchen, bedroom, home office
- `classroom`: classroom, lecture hall, training room
- `stage`: theatre, concert or conference stage, auditorium
- `warehouse`: storage, logistics, loading docks
- `factory`: manufacturing floor, workshop, lab bench, construction site
- `retail`: shop, mall, market
- `restaurant`: restaurant, bar, cafe, kitchen of a venue
- `hospital`: hospital, clinic, medical facility
- `vehicle`: inside a car, bus, train, plane, boat
- `transit`: station, airport, platform, port
- `street`: street, sidewalk, road, square
- `urban_outdoor`: other built-up outdoor space (rooftop, parking lot, stadium exterior)
- `nature`: park, forest, beach, mountains, countryside, sea
- `sports_venue`: pitch, court, gym, arena (indoor or outdoor)
- `screen`: no physical space is shown: screen recording, slides, animation, graphics, text
- `other`: a physical space that fits none of the above
- `unknown`: not enough visual evidence to tell

Guidelines:
- Return exactly one entry per scene, with `scene` set to the scene index (0 to $scene_count - 1).
- Judge mainly from the keyframes; use the scene's setting and description as supporting text.
- `space`: `indoor`, `outdoor`, `mixed` (e.g. cuts between both inside one scene) or `unknown`.
- `confidence` is 0.0-1.0. Use `unknown` rather than guessing when confidence would be below 0.3.
- If a scene mixes spaces, pick the one on screen for most of the scene.

# Source
$source

# Scenes ($scene_count total; times in seconds)
$scenes
