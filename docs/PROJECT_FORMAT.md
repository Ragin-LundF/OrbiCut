# Project format and rules

Projects are JSON files (suggested suffix `.orbicut.json`).
They hold edit decisions, never footage. All times are source seconds.

## Schema version 2

| Field | Meaning |
|---|---|
| `schema_version` | 2 |
| `source` | Absolute path of the video |
| `source_relative` | Path relative to the project file, or `null`. An existing relative file wins |
| `duration`, `fps` | Positive finite numbers |
| `rules` | See below |
| `clips` | Ordered, non-overlapping ranges within the duration |

Clip:

| Field | Default | Meaning |
|---|---|---|
| `start`, `end` | required | Range `[start, end)` |
| `label` | required | Description shown in the UI |
| `keyframes` | required (may be empty) | Camera path |
| `enabled` | true | Part of the export |
| `zoom` | 1.0 | 0.5 to 4 |
| `view` | `normal` | `normal`, `wide` (an overview, bent like a planet) or `planet` |
| `transition` | `cut` | Into this clip: `cut`, `fade`, `whip`, `planet`; without effect in the first clip of the film |
| `pinned` | false | A user decision that a new analysis keeps |
| `reviewed` | false | The user has looked at the clip and kept, removed or restored it |

Keyframe: `time` (strictly increasing, inside the clip), `yaw` in degrees (may be unwrapped
beyond ±180), `pitch` (-90 to 90, or `null` to follow the rules; set in all keyframes of a clip
or in none), `user` (set by hand).

## Rules

`config/default.json` holds the default profile; `analyze --rules` accepts the same fields.
All numbers must be finite.

| Field | Default | Valid | Meaning |
|---|---|---|---|
| `sample_seconds` | 1.0 | 0.1 to 10 | Analysis sampling interval |
| `min_clip_seconds` | 2.0 | > 0, <= maximum | Soft minimum clip length |
| `max_clip_seconds` | 8.0 | >= minimum | Hard maximum clip length |
| `group_gap_degrees` | 25.0 | 1 to 180 | Angular grouping distance, used by `evaluate` only |
| `max_pan_speed` | 6.0 | > 0, <= 60 | Degrees per second, excluding rotation compensation |
| `fov` | 75.0 | 20 to 140 | Horizontal field of view in degrees |
| `pitch` | -12.0 | -60 to 60 | Camera tilt; positive looks up |
| `max_shot_seconds` | 24.0 | > 0 | Vary the shot after this time |
| `planet_every_seconds` | 300.0 | >= 0 | Minimum distance between tiny planets; 0 means none |
| `prefer_front` | true | true, false | Show arriving rather than leaving groups |
| `skip_empty` | true | true, false | A new analysis removes stretches in which nothing happens |
| `show_visitors` | false | true, false | A new analysis looks at people who come right up to the camera and stay |
| `max_zoom` | 1.4 | 1 to 2 | Zoom of the close-ups that a new analysis chooses; 1 means none |
| `usual_zoom` | 1.0 | 0.6 to 1 | Zoom of the other normal shots in a new analysis; smaller shows more |
| `opening` | `planet` | `planet`, `fade`, `cut` | How the film begins; `cut` means no effect |

Very short sources or infeasible minimum/maximum combinations can produce shorter clips.

## Compatibility

- Schema 1 lacks only `source_relative`. It loads unchanged and is written as schema 2 on the
  next save. A removed rule, `smoothing`, is ignored; projects without `pitch` keep a level
  horizon (0).
- Files without `opening` get it from the transition of their first clip, even if that clip is
  removed.
- Files without `prefer_front`, `skip_empty`, `show_visitors`, `max_zoom` or `usual_zoom` get the
  default; their clips stay as they are until the next analysis.
- Versions that do not know the view `wide` reject files that use it.
- Files without `reviewed` load with no clip reviewed. A new analysis keeps the mark only of clips
  that it keeps, the pinned ones.
- Clip labels are stored in English and translated only for display. Known German labels of
  older projects are converted on load.
- Unknown versions, unknown fields and invalid values are rejected with the field name.
- Version 0.1.0 cannot open schema 2 files.
- A relinked video must match duration (within one frame) and frame rate (within 0.01).
- Saving is atomic and keeps the previous file as `<name>.bak`. A project can never overwrite
  its source video.
