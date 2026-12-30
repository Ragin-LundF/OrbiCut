# User guide

## Start

```bash
orbicut gui
```

The interface is English. **Project** at the top left → **Language** switches it to German at once;
the choice is remembered.

The start page lists the projects you saved or opened last. Click one to go on with it, or drop a
video or project file on the page.

## Workflow

1. **Open video**: a stitched 2:1 equirectangular file. Or **Open project** to continue.
2. **Analyze**. A window asks what to look for and how long clips may be; **Start analysis** creates
   the clips. It can be cancelled at the top of the window.
3. A card on the picture shows the result and leads to the clips that need a look.
4. Go through the clips in the list at the left: **Keep & next (Enter)** or **Remove (E)**.
5. **Save** the project (suggested suffix `.orbicut.json`). A dot marks unsaved changes.
6. **Export**: choose folder and name; **Change** opens format (MP4, MKV), encoding, resolution,
   quality and bitrate. Enter starts with the last choices.

**All clips** at the bottom right holds field of view, tilt and the opening of the film; changes
show at once. To change clip lengths, pan speed or other rules, choose **Analyze again**. Rules are
explained in [Project format](PROJECT_FORMAT.md#rules).

## The clip list

- **All** and **To check** choose which clips are listed; the button beside them also offers your
  own and the removed ones. The bar below shows how many you have reviewed.
- **Keep & next** marks a clip as reviewed and goes to the next one of the list. The mark is saved
  with the project.
- Removed clips stay in the list in grey and show “–” instead of a time. **Restore (E)** brings a
  clip back.
- The small pictures appear once the video has been analyzed with this version. They are kept in the
  cache folder of the computer, for the last five videos and up to 500 MB, not in the project.

## Playback

The buttons below the picture go to the start, back 30 seconds, to the previous clip, play or pause,
stop, to the next clip, forward 30 seconds and to the end. **Stop** returns to where playing began.
While **Repeat the selected clip** at the left is on, only that clip is played, again and again. The marks on the position bar show your own clips, clips to check and places where
something was removed.

## Editing

| Goal | How |
|---|---|
| Leave a clip out, or bring it back | Select it, **Remove (E)** or **Restore (E)** |
| Change direction, zoom, view or transition | Select the clip, open **Clip (A)** at the right |
| Aim the camera | Drag the picture |
| Zoom the clip in the picture | Mouse wheel or pinch on the picture; it applies to the whole clip at once, without a keyframe |
| Keep that view | **Keyframe (K)** |
| Follow a group | **Follow (G)**, then click the group |
| Cut out a part | **Cut out (X)** at one end, and again at the other; Esc cancels |
| Move the start or end of a clip | Drag its edge on the timeline; or select it, go to the picture and press **Begin here (I)** or **End here (O)** |
| Watch the film in full screen | **Full screen (F)**; F or Esc leaves it |
| See the timeline larger or smaller | **+** and **−**, **Whole film**; Ctrl (Mac: Cmd) and the mouse wheel; pinch on a trackpad |
| Move along the zoomed timeline | Mouse wheel, trackpad or the bar below it |
| Take back a change, or bring it back | **Undo**, **Redo** |

- Keyframes within 30 seconds of each other form one smooth camera move. After the last one the
  view holds to the end of the clip. Dots on the timeline mark them.
- Timeline, position and the times in the list count in the finished film: after a removal both
  ends move together. A small red triangle marks the place.
- Zoom in to see the picture of every clip on the timeline. The view of the whole film has room for
  a few only; each shows the clip at its middle. Clips to check, your own ones and removed parts are
  marked.
- Moving the cut between two clips makes one longer and the other shorter. Beside a removed part
  or at the ends of the film the clip alone gets shorter or longer. A lengthened clip holds its
  first or last view there.
- In a long film zoom in until the clip is wide enough to take its edge, or use I and O.
- In full screen the controls float over the picture and hide with the mouse pointer after 2.5
  seconds; any mouse move or key brings them back. Dragging the picture and all keys work there
  too, except A.
- The zoomed timeline follows the position. Scroll away to look elsewhere; it returns when you
  jump to another position.
- Dragging and keyframes are not possible inside a tiny planet or a transition.
- Following lasts about 12 seconds, shorter before your next own edit. If the group is lost,
  click again. Press G again to cancel the choice.
- Your edits are kept when you analyze again.

## Keyboard

**?** shows this list in the app.

| Key | Action |
|---|---|
| Space | Play or pause |
| S | Stop and return to where playing began |
| Left / Right | 1 second back / forward; with Shift 5 seconds |
| J / L | 30 seconds back / forward |
| , / . | Previous / next chapter (clip) |
| Home / End, or Shift+J / Shift+L | Start / end of the film |
| Up / Down | Previous / next clip in the list |
| N | Next clip to check |
| Enter | Keep the clip and go on |
| E, Backspace or Delete | Remove or restore the clip |
| A | Settings of this clip |
| K | Set keyframe |
| G | Follow group |
| X | Cut out a part: press at both ends |
| I / O | Selected clip begins / ends with the picture shown |
| F | Full screen on / off |
| Esc | Cancel a cut, cancel following in full screen, or leave full screen |
| + / − | Zoom the timeline |
| Cmd+S / Ctrl+S | Save |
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

**Opening** under **All clips** sets how the film begins: planet flight, fade in or none. It stays
with the film, however often you remove or trim the beginning. The first clip therefore has no
transition of its own. If hardly anything happens at first, the card after the analysis offers to
begin the film later; you can bring the part back by restoring its clips.

## Faces instead of backs

**Prefer groups from the front** makes the analysis find out which way people walk past the camera
and stay on the street where they arrive. It rarely turns to those who leave or to the pavement
behind the camera. You choose it when you start an analysis. Switch it off if the camera moved to
another place during the recording, or if people walk in all directions.

## Your own defaults

**Save as default** at the bottom of the analysis window keeps all its settings, together with field
of view, tilt and opening, for videos you open from then on. Existing projects keep their own.

## Zoom and close-ups

**Usual zoom**, chosen when you start an analysis, sets how near most shots are: at 0.8 they show
about a quarter more than at 1.

When nothing better is to be seen elsewhere, a long shot is broken up by a wider picture and now and
then by a close-up. **Max. zoom**, chosen when you start an analysis, limits these close-ups: more
zoom looks less sharp, and 1 leaves them out. You can still zoom every clip yourself.

## Empty scenes

With **Leave out empty scenes**, chosen when you start an analysis, it removes stretches of 12
seconds or more in which the street is free and hardly anything moves. The card after the analysis
says how many there are; **Show them** lists them. Click one to look at it and choose **Restore (E)**
to bring it back. Sound and music jump where a scene is left out. This needs a camera that stands still and a
film of at least two minutes.

## People who come up to the camera

**Show people who come up to the camera** makes the analysis look for performers who stop within
about two metres for several seconds. These clips are called **Close to the camera**. Most are
overviews that show the visitor together with your own group, some close, some almost like a tiny
planet; now and then one is a close-up. Change it under **View** and with the zoom: **Overview**
with a smaller zoom shows more, **Normal** brings the visitor near. The directions in which your own group stands most of the time are left out. It is off at
first; switch it on when you start an analysis. Some of these clips will show somebody who only
passes closely: go through them and turn the camera where you like. This needs a camera that stands
still.

## Which format?

MP4 with H.264 plays on every device. H.265 and AV1 make smaller files but need newer devices, and
encoding takes longer. MKV is meant for media players and archives. An encoding that the installed
FFmpeg lacks cannot be chosen.

**Quality** fills in a **Bitrate** that suits encoding, resolution and frame rate; you can change it.
Choosing a quality again returns to its value. The file size shown follows from it and from the
length of the film. The exact size can differ a little.

4K export takes much longer than 1080p. A 75-degree view covers only part of the panorama, so
4K mainly enlarges unless the source is very large.
