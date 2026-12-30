# Architecture

A modular Python desktop application. The command line and the PySide6 GUI call the same
services. There is no server, cloud pipeline, database or plugin framework.

```mermaid
flowchart LR
  GUI[gui] --> Project[project]
  CLI[cli] --> Analysis[analysis]
  GUI --> Analysis
  Analysis --> Project
  GUI --> Media[media]
  CLI --> Media
  Analysis --> Media
  Media --> Camera[camera]
  GUI --> Camera
  Camera --> Project
  Media --> FFmpeg[FFmpeg / ffprobe]
```

The diagram shows the main dependencies.

## Layout under `src/orbicut/`

| Path | Responsibility |
|---|---|
| `cli.py`, `demo.py` | Command line entry points; synthetic panorama |
| `i18n/` | Translation; English source text is the key, `de.py` holds German |
| `project/model.py` | `Rules`, `Keyframe`, `Clip`, `Project` and validation |
| `project/editing.py` | Split, insert, move an edge, add keyframe; film times, jumps and chapters |
| `project/storage.py` | Save and load JSON, migrations |
| `camera/projection.py` | Equirectangular geometry |
| `camera/shots.py` | Virtual camera, transitions, overview, tiny planet, render |
| `media/ffmpeg.py` | Cancellable subprocess |
| `media/source.py` | Probe and source checks |
| `media/streaming.py` | Picture and sound decoding for the preview |
| `media/panoramas.py` | Cache of small panoramas for the clip pictures |
| `media/export.py` | Render, encode, join, sound, publish |
| `analysis/` | `motion`, `walking` (where groups come from), `street` (how full the street is), `visitors` (who stays right beside the camera), `planner`, `analyze`, `tracking`, `evaluation`; `people` is the HOG baseline used only by `evaluate` |
| `gui/` | The desktop application, see below |

The `project` package is independent of Qt, OpenCV and FFmpeg. Rules example:
`config/default.json`.

### Inside `gui/`

`app` starts the application. `window` arranges the parts, connects them and keeps them in step
with the project. It holds the project itself and whether it has unsaved changes.

| Modules | Responsibility |
|---|---|
| `start_page`, `recent` | First page; the projects used last |
| `header`, `job_strip`, `toast` | Top row; the running job in it; short messages with undo |
| `deck`, `scrubber` | Playback buttons; the position bar with its marks |
| `rail`, `panel`, `controls` | Tools at the right edge; settings of a clip and of all clips; their buttons and sliders |
| `clip_list`, `clip_model`, `clip_view` | Clip list with filters; its data; how it is painted |
| `timeline_box`, `timeline`, `filmstrip` | Frame of the timeline; mouse, zoom and trimming; how it is painted |
| `thumbnails` | Pictures of the clips, made in a thread from `media/panoramas`. List and timeline each announce which clips they show; other requests are dropped |
| `analyze_card`, `result_card`, `badge` | Cards over the picture before and after the analysis; clip and state on the picture |
| `widgets`, `elided_label` | The picture (`Preview`) and shared helpers such as `clock`; text that is shortened to fit |
| `viewer` | The frame on screen, its position in the film, moving through the film |
| `player` | Playback with the sound clock, single frames while seeking |
| `camera_tools` | Drag, keyframes, follow a group |
| `clip_editing`, `history` | Remove, trim and change clips; undo and redo |
| `project_files`, `recovery` | Open, save, relink and export; automatic backup |
| `jobs`, `worker` | The one long job with progress, cancelling and closing; its thread |
| `analysis_job` | Starts the analysis and takes over its suggestions |
| `full_screen` | Shows only the picture with the deck floating over it; hides deck and pointer while nothing is done |
| `analysis_dialog`, `export_dialog`, `shortcuts_dialog`, `dialog_parts` | Options asked before a job starts; list of keys; what the dialogs share |
| `texts`, `theme`, `icons` | Live language switch; colours and stylesheet; SVG line icons |

The tools (`viewer` to `full_screen`) are objects that own their state and get the window; the
window has one of each, for example `window.history`.

## Coordinates and time

Panorama u = 0.5 is yaw 0; positive yaw turns right; the seam is at ±180 degrees. v = 0.5 is
the horizon and v grows downwards. Pitch is positive upwards, roll is zero. The field of view
is horizontal; the vertical one follows the output aspect ratio. Yaw may be unwrapped and is
interpolated along the shortest arc. All project times are source seconds. Output uses the
source frame rate. Clip boundaries snap to the source frame grid.

## Analysis pipeline

1. Check the file and require stitched 2:1 input.
2. Stream 960x480 gray samples from FFmpeg. With keyframes at most about 2 s apart only those
   are read; otherwise the whole video is decoded.
3. Estimate panorama rotation from the skyline and align samples to fixed scene directions. A large
   jump means joined recordings; its exact time is looked up and becomes a clip boundary.
4. Measure salient movement per direction against a median background.
5. Unless switched off, compare pairs of pictures from up to 90 moments by optical flow. The widest
   range in which nearly everyone moves to the same side is the street; the half where people
   leave and everything beside the street get a lower weight.
6. Plan one calm shot per time window, with cuts, close-ups, transitions and tiny planets,
   and write keyframes. Windows without enough movement are marked for review.

A new analysis puts the user's pinned clips back over their ranges.

## Preview

FFmpeg decodes picture (reduced size) and sound continuously into bounded queues. The picture
follows the sound clock and skips late frames. Stills after seeking are read in the background.
Preview and export share the renderer in `camera/`.

## Export pipeline

Each enabled clip is decoded in order, rendered by several threads and piped as raw video into
FFmpeg (H.264, H.265 or AV1). The segments are joined while one continuous sound stream, cut to the sample
count of the pictures, is encoded to AAC. The finished file is published with an
exclusive hard link in the destination folder, so existing files and the source are never
overwritten. Temporary folders are removed on success, failure and cancellation. Publication
therefore needs a file system with hard links.

## Threading and failures

Analysis, export, following and preview decoding run in worker threads; results, errors and
progress reach the UI as Qt signals. Controls that change data are disabled during jobs.
Services take a `threading.Event` for cancellation and a percent callback; a watcher
thread kills FFmpeg on cancellation. Closing the window cancels first and closes after cleanup.
Expected input and process errors are shown in the GUI and give a failing exit code on the
command line.
