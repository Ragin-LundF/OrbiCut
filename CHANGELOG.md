# Changelog

## Unreleased

### Added

- Turn the camera by dragging the picture and set keyframes (K); the camera moves smoothly
  between keyframes at most 30 seconds apart.
- Follow a group (G): click it and the camera follows for about 12 seconds; the path and the
  points found are shown live.
- Remove marked parts (X at both ends) and undo for clip edits. A new analysis keeps all manual
  edits.
- Trim clips: drag a clip edge on the timeline, or let the selected clip begin (I) or end (O)
  with the picture shown. Cut-off footage stays available as a removed clip.
- Prefer groups from the front: the analysis finds out which way people walk and rarely shows
  their backs. Can be switched off; without a common walking direction nothing changes.
- Opening effect for the film: planet flight, fade in or none. It applies to whichever clip comes
  first and may last longer than that clip.
- After the analysis, a quiet beginning is offered for removal.
- Export as MKV and with H.265 or AV1, in three quality levels; `--codec` and `--quality` on the
  command line.
- Full-screen preview (F): only the picture and the playback bar; Esc or F leaves it.
- Timeline zoom: + and −, Ctrl/Cmd with the mouse wheel, or pinching; the wheel scrolls.
- Redo for clip edits.
- Timeline, position and table show the finished film without gaps at removed parts.
- Preview with original sound; playback skips removed clips.
- Export in 720p, 1080p or 4K (`--size` on the command line).
- Cuts, close-ups, crossfade, whip pan and planet transitions, and tiny planet views,
  automatic and editable per clip.
- Automatic backup of unsaved changes, offered for restore after a crash.
- Cancellable analysis and export with progress; Ctrl+C on the command line exits with 130.
- Relinking of missing or mismatching source videos; the previous project file is kept as
  `.bak`.
- `evaluate` command to measure proposals against annotations.
- English user interface (default), switchable to German.

### Changed

- One **Export** button opens a dialog with folder, name, format, encoding, resolution and quality.
  It remembers the last choices and picks a free name if the file exists.
- The analysis takes longer when it looks for the walking direction (about 20 s more for 95 minutes
  of 8K).
- The transition of the first clip has no effect any more; the opening takes its place. Older
  projects keep how they begin. A project whose planet flight was removed gets it back.
- The export file must end in `.mp4` or `.mkv`.
- **Renamed to Orbicut**: package and command are now `orbicut`, suggested project
  suffix is `.orbicut.json`. Old `.fc.json` projects still open. The scope is a general 360
  editor; parades are the first use case.
- Code is organized into packages by responsibility (`project`, `camera`, `media`, `analysis`,
  `gui`, `i18n`). The default rules file is `config/default.json`.
- Analysis finds moving groups instead of detecting persons and reads keyframes only where
  possible.
- Calm camera: one fixed view or slow pan per clip with compensation of panorama rotation.
- Rules: new `max_pan_speed`, `pitch`, `max_shot_seconds`, `planet_every_seconds`;
  `smoothing` is gone and must be removed from custom rule files. Default field of view is 75.
- Project schema 2 adds a relative source reference. Schema 1 still loads; version 0.1.0
  cannot open schema 2.
- Redesigned dark interface.
- Faster export and smooth preview playback; seeking no longer blocks the window.
- Repository documentation is English and reorganized under `docs/`.

### Fixed

- The preview no longer skips the first pictures when the sound output is slow to open.
- The X key works for the end of a removed part as well; it was lost after the first press.
- Sound gaps at every clip boundary and growing sound/picture offset in exports.
- Export failed when a clip boundary lay between two frames.
- FFmpeg failures show FFmpeg's message instead of a broken-pipe error.
- Damaged project files name the offending field.

## 0.1.0 — 2026-12-26

First prototype.

- OpenCV-based 360 view and local HOG group proposals.
- Rule-based time segments, horizontal camera keyframes and JSON projects.
- PySide6 preview and timeline, clip selection and manual view direction.
- CLI, synthetic demo, FFmpeg MP4 export with optional original sound.
- Automated domain, geometry, GUI smoke and media integration tests.
