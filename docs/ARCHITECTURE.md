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
| `project/editing.py` | Split, insert, move an edge, add keyframe |
| `project/storage.py` | Save and load JSON, migrations |
| `camera/projection.py` | Equirectangular geometry |
| `camera/shots.py` | Virtual camera, transitions, tiny planet, render |
| `media/ffmpeg.py` | Cancellable subprocess |
| `media/source.py` | Probe and source checks |
| `media/streaming.py` | Picture and sound decoding for the preview |
| `media/export.py` | Render, encode, join, sound, publish |
| `analysis/` | `motion`, `walking` (where groups come from), `planner`, `analyze`, `tracking`, `evaluation`; `people` is the HOG baseline used only by `evaluate` |
| `gui/` | `app` (startup), `window` (ties everything together), `player` (playback with sound clock), `camera_tools` (drag, keyframes, follow a group), `sidebar`, `clip_table`, `widgets` (preview, timeline), `export_dialog`, `recovery` (automatic backup), `worker` (background jobs), `texts` (live language switch), `theme` |

The `project` package is independent of Qt, OpenCV and FFmpeg. Rules example:
`config/default.json`.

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
3. Estimate panorama rotation from the skyline and align samples to fixed scene directions.
4. Measure salient movement per direction against a median background.
5. Unless switched off, compare pairs of pictures from up to 90 moments by optical flow. The widest
   range in which nearly everyone moves to the same side is the street; the half where people
   leave gets a lower weight.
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
