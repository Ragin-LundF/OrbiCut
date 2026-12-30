# Changelog

## Unreleased

### Added

- New interface: clip list with pictures at the left, playback below the picture, editing tools and
  settings at the right, a filmstrip as timeline.
- Start page with the projects used last; videos and projects can be dropped on it.
- Playback buttons and keys for start, end, 30 seconds back and forward, previous and next clip, and
  stop. The selected clip can be repeated.
- Review clips one by one: **Keep & next** (Enter) and **Remove** (E), filters for clips to check,
  your own and removed ones, and a mark for reviewed clips that is saved in the project. Earlier
  versions cannot open projects saved with it.
- After an analysis a card shows the result, offers to leave out a quiet beginning and leads to the
  clips that need checking.
- Messages offer **Undo** after an edit. A dot shows unsaved changes; Cmd/Ctrl+S saves. **?** lists all
  keys.
- Zoom with the mouse wheel or by pinching on the picture; it applies to the clip shown.
- Turn the camera by dragging the picture and set keyframes (K); the camera moves smoothly
  between keyframes at most 30 seconds apart.
- Follow a group (G): click it and the camera follows for about 12 seconds; the path and the
  points found are shown live.
- Remove marked parts (X at both ends) and undo for clip edits. A new analysis keeps all manual
  edits.
- Trim clips: drag a clip edge on the timeline, or let the selected clip begin (I) or end (O)
  with the picture shown. Cut-off footage stays available as a removed clip.
- Prefer groups from the front: the analysis finds out which way people walk and rarely shows
  their backs. Can be switched off; without a common walking direction nothing changes. The camera
  stays on the street where they arrive and no longer turns to the pavement behind it.
- Opening effect for the film: planet flight, fade in or none. It applies to whichever clip comes
  first and may last longer than that clip.
- Show people who come up to the camera: as an option the analysis finds performers who stop right
  beside it. Changing overviews, up to almost a tiny planet, show them together with the camera
  people; close-ups are rare. Off by default.
- Overview as a third view beside Normal and Tiny planet.
- Bitrate in the export dialog: the quality suggests it, you can change it, and the expected file
  size is shown. The app exports with this average bitrate; the command line still uses a constant
  quality.
- Fewer and wider close-ups: long shots mostly cut to a wider picture instead. The analysis dialog
  has a limit, **Max. zoom** (1.4 at first, 1 for no close-ups); before it was always 1.6.
- **Usual zoom** in the analysis dialog (0.6 to 1): how much of the scene all other shots show.
- The timeline also shows pictures when the whole film is in view.
- **Save as default** in the analysis dialog: new videos start with these settings.
- Leave out empty scenes: the analysis removes stretches of 12 seconds or more in which the street
  is free and hardly anything moves. They stay in the list and can be brought back. Can be
  switched off.
- Export as MKV and with H.265 or AV1, in three quality levels; `--codec` and `--quality` on the
  command line.
- Full screen (F): only the picture. Playback, Remove and Keep & next float over it and hide with the
  mouse pointer after 2.5 seconds; Esc or F leaves it.
- Timeline zoom: + and −, Ctrl/Cmd with the mouse wheel, or pinching; the wheel scrolls.
- Redo for clip edits.
- Timeline, position and list show the finished film without gaps at removed parts.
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

- The export dialog shows folder and name first; format, encoding, resolution and quality are behind
  **Change**. It warns about clips that have not been checked. The analysis dialog has the same look.
- **Analyze** first asks for its options in a dialog; they moved there from the side panel.
- The automatic camera no longer pans away from a group to a wall or an empty place, and rarely
  looks where next to nothing happens during the whole film.
- One **Export** button opens a dialog with folder, name, format, encoding, resolution and quality.
  It remembers the last choices and picks a free name if the file exists.
- The analysis takes longer when it looks for the walking direction (about 20 s more for 95 minutes
  of 8K).
- The transition of the first clip has no effect any more; the opening takes its place. Older
  projects keep how they begin. A project whose planet flight was removed gets it back.
- The export file must end in `.mp4` or `.mkv`.
- The suggested project suffix is `.orbicut.json`. The scope is a general 360 editor; parades are
  the first use case.
- Code is organized into packages by responsibility (`project`, `camera`, `media`, `analysis`,
  `gui`, `i18n`). The default rules file is `config/default.json`.
- Analysis finds moving groups instead of detecting persons and reads keyframes only where
  possible.
- Calm camera: one fixed view or slow pan per clip with compensation of panorama rotation.
- Rules: new `max_pan_speed`, `pitch`, `max_shot_seconds`, `planet_every_seconds`;
  `smoothing` is gone and must be removed from custom rule files. Default field of view is 75.
- Project schema 2 adds a relative source reference. Schema 1 still loads; version 0.1.0
  cannot open schema 2.
- Times from one hour on show hours: 1:32:04 instead of 92:04.
- Redesigned dark interface: new colours, line icons, slim scroll bars that are always visible, and
  digits of equal width in all times. Clips on the timeline show their state by symbol and colour.
- The window fits on a screen of 1280x800; the settings scroll if they do not fit. The mouse wheel
  no longer changes a setting by accident.
- Faster export and smooth preview playback; seeking no longer blocks the window.
- Repository documentation is English and reorganized under `docs/`.

### Fixed

- Far fewer clips marked for checking without need: groups that come from far away or stand still
  fill the street, even if they hardly move in the picture. This needs **Leave out empty scenes**.
- Videos joined from several recordings: the analysis lost the directions where the panorama jumps and
  then aimed beside the road. It now finds such jumps and begins a new clip exactly at the
  join.
- The analysis dialog opened too low and hid its fine tuning; both dialogs now write numbers in the
  chosen language.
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
