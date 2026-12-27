# Orbicut

A local desktop editor that turns long 360-degree recordings into flat videos. Orbicut looks
for movement, proposes calm camera shots and cuts, and lets you correct them before you export.
A carnival parade was the first use case; the editor works for any stitched 360 footage with a
roughly stationary camera.

Everything runs on your computer: no cloud, no upload, no telemetry. The source video is never
modified.

![Orbicut with the clip list at the left, the picture, and the timeline below](docs/images/editor.webp)

## Highlights

- Automatic edit: movement analysis, smooth pans, cuts, close-ups, transitions, tiny planets.
- Direct the camera yourself: drag the picture, set keyframes, or click a group to follow it.
- Preview with original sound, graphical timeline, remove unwanted parts, undo.
- MP4 and MKV export (H.264, H.265, AV1) in 720p, 1080p or 4K; cancellable, with progress.
- English user interface, switchable to German.
- GUI and command line.

## Screenshots

Every clip has its own direction, zoom, view and transition. **Overview** shows far more than a
normal lens:

![An overview with the settings of the clip at the right](docs/images/overview.webp)

A **tiny planet** shows the whole street at once:

![A tiny planet in the editor](docs/images/planet.webp)

You choose what the analysis looks for, and how the film is exported:

| Analysis | Export |
|---|---|
| <img src="docs/images/analysis.webp" width="400" alt="Options of the analysis"> | <img src="docs/images/export.webp" width="400" alt="Format, encoding, resolution, quality and bitrate of the export"> |

The street and its people are drawn; no real footage is shown.

## Requirements

- Python 3.12
- FFmpeg and ffprobe on `PATH`
- A stitched 2:1 equirectangular video (MP4, MOV, MKV or AVI)

## Install

```bash
python3.12 -m venv .venv312
source .venv312/bin/activate
python -m pip install -r requirements-lock.txt
python -m pip install --no-deps -e .
```

The pinned versions were tested on macOS (Apple silicon). Other platforms are not validated.

## Quick start

```bash
orbicut gui
```

Open a video, press **Analyze**, check the clips, then **Export**.

To try the workflow without footage, on the command line:

```bash
mkdir -p runs
orbicut demo runs/demo.mp4
orbicut analyze runs/demo.mp4 runs/demo.orbicut.json --rules config/default.json
orbicut export runs/demo.orbicut.json runs/demo-cut.mp4 --size 1080p
```

The demo is synthetic and silent. It shows the workflow, not the quality on real footage.

## Documentation

- [User guide](docs/USER_GUIDE.md)
- [Features and limits](docs/FEATURES.md)
- [Project format and rules](docs/PROJECT_FORMAT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Development](docs/DEVELOPMENT.md)
- [Evaluation](docs/EVALUATION.md)
- [Changelog](CHANGELOG.md)

## Limits

Orbicut does not recognize who or what a group is. It assumes a roughly stationary camera and a
mostly level panorama. There is no raw fisheye stitching, no HDR or 10-bit workflow, and the
output is a flat video without 360 metadata. See [Features and limits](docs/FEATURES.md).

## License

[MIT](LICENSE)
