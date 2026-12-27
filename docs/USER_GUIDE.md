# User guide

## Start

```bash
orbicut gui
```

The interface is English. The list at the bottom right switches it to German at once; the
choice is remembered.

## Workflow

1. **Open video**: a stitched 2:1 equirectangular file. Or **Open project** to continue.
2. Adjust the rules in the side panel.
3. **Analyze**. This creates the clips; it can be cancelled.
4. Review: click the timeline or the table, play the preview, correct what you like.
5. **Save** the project (suggested suffix `.orbicut.json`).
6. **Export**: choose folder, name, format (MP4, MKV), encoding, resolution and quality. Enter
   starts with the last choices.

Changes to field of view and tilt show at once. Changes to clip lengths, pan speed and other
planning rules need a new analysis. Rules are explained in
[Project format](PROJECT_FORMAT.md#rules).

## Editing

| Goal | How |
|---|---|
| Leave a clip out | Untick it in the table |
| Change direction, zoom, view or transition | Select the clip, use the side panel |
| Aim the camera | Drag the picture |
| Keep that view | **Set keyframe (K)** |
| Follow a group | **Follow group (G)**, then click the group |
| Cut out a part | **Remove from here (X)** at one end, **Remove up to here (X)** at the other |
| Move the start or end of a clip | Drag its edge on the timeline; or select it, go to the picture and press **Begin here (I)** or **End here (O)** |
| Watch the film in full screen | **Full screen (F)**; F or Esc leaves it, the space bar plays and pauses |
| See the timeline larger or smaller | **+** and **−**; Ctrl (Mac: Cmd) and the mouse wheel; pinch on a trackpad |
| Move along the zoomed timeline | Mouse wheel, trackpad or the bar below it |
| Take back a change, or bring it back | **Undo**, **Redo** |

- Keyframes within 30 seconds of each other form one smooth camera move. After the last one the
  view holds to the end of the clip. Dots on the timeline mark them.
- Timeline, position and the times in the table count in the finished film: after a removal both
  ends move together. A small triangle marks the place. To get a part back, tick its clip in the
  table again; removed clips show “–” instead of times.
- Moving the cut between two clips makes one longer and the other shorter. Beside a removed part
  or at the ends of the film the clip alone gets shorter or longer. A lengthened clip holds its
  first or last view there.
- In a long film zoom in until the clip is wide enough to take its edge, or use I and O.
- Dragging the picture and all keys for editing work in full screen too.
- The zoomed timeline follows the position. Scroll away to look elsewhere; it returns when you
  jump to another position.
- Dragging and keyframes are not possible inside a tiny planet or a transition.
- Following lasts about 12 seconds, shorter before your next own edit. If the group is lost,
  click again. Press G again to cancel the choice.
- Your edits are kept when you analyze again.

## Keyboard

| Key | Action |
|---|---|
| K | Set keyframe |
| G | Follow group |
| X | Remove from here / up to here |
| I / O | Selected clip begins / ends with the picture shown |
| F | Full-screen preview on / off |
| Esc, space | In full screen: leave; play or pause |
| + / − | Zoom the timeline |
| Cmd+Z / Ctrl+Z | Undo |
| Shift+Cmd+Z / the system's redo key | Redo |

## Command line

```bash
orbicut demo OUTPUT.mp4
orbicut analyze SOURCE PROJECT [--rules config/default.json]
orbicut export PROJECT OUTPUT.mp4|OUTPUT.mkv [--size 720p|1080p|4k]
               [--codec h264|h265|av1] [--quality small|standard|high]
orbicut evaluate PROJECT ANNOTATION.json
orbicut gui
```

Errors end with exit code 1; Ctrl+C cleans up and ends with code 130.

## Saving and recovery

- Saving replaces the project file and keeps the previous version once as `<name>.bak`; open it
  with **Open project**.
- Unsaved changes are backed up automatically to the application data folder, never to your
  project file. After a crash the next start offers to restore them. If the video is not
  reachable then, the backup is kept under a dated name.
- Only the first running window makes automatic backups. Undo and redo history is not recovered.

## Troubleshooting

| Problem | What to do |
|---|---|
| Video is rejected | It must be a stitched 2:1 file the decoder can read; check with `ffprobe` |
| FFmpeg missing | Install FFmpeg and ffprobe and put them on `PATH` |
| Source video moved | Open the project in the GUI and choose the video; length and frame rate must match |
| Destination exists | Orbicut never overwrites; the dialog adds a number, the command line asks for a new name |
| Export fails when finishing | The destination drive must support hard links; export to another drive |
| Project is damaged | Open `<name>.bak` |
| Camera points the wrong way | Drag and set a keyframe, or follow a group |
| No sound in the preview | Check the computer's default audio output |

## Beginning of the film

**Opening** in the side panel sets how the film begins: planet flight, fade in or none. It stays
with the film, however often you remove or trim the beginning. The first clip therefore has no
transition of its own. If hardly anything happens at first, Orbicut offers after the analysis to
begin the film later; you can bring the part back by ticking its clips.

## Faces instead of backs

**Prefer groups from the front** makes the analysis find out which way people walk past the camera
and choose arriving groups more often. It takes effect with a new analysis. Switch it off if the
camera moved to another place during the recording, or if people walk in all directions.

## Which format?

MP4 with H.264 plays on every device. H.265 and AV1 make smaller files but need newer devices, and
encoding takes longer. MKV is meant for media players and archives. An encoding that the installed
FFmpeg lacks cannot be chosen.

4K export takes much longer than 1080p. A 75-degree view covers only part of the panorama, so
4K mainly enlarges unless the source is very large.
