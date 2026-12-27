# Features

What Orbicut can do today, and where it stops.

## Input and projects

- Stitched 2:1 equirectangular video (MP4, MOV, MKV, AVI; actual codec support depends on the
  installed decoders).
- Nondestructive: a project stores edit decisions only. The source is never written.
- JSON projects with validation, relinking of moved videos, one backup of the previous version
  and crash recovery for unsaved work. See [Project format](PROJECT_FORMAT.md).

## Automatic edit

- Movement analysis: finds what moves in front of a standing background, compensating the
  panorama's own rotation. Reads only keyframes when they are about 2 s apart or less.
- One calm shot per clip (fixed view or eased pan with a speed limit).
- Cuts to other busy directions, close-ups, crossfade, whip pan and planet transitions, and
  tiny planet views.
- Prefers groups that arrive to groups that leave, so that faces are seen rather than backs. This
  follows from the walking direction and can be switched off.
- Opening effect of the film (planet flight, fade in, none), whichever clip comes first.
- Offers to leave out a quiet beginning; nothing is removed without asking.
- Clips with little movement are marked for manual review; no footage is dropped.
- Adjustable rules, for example clip length, pan speed, field of view and tilt.

## Manual editing

- Graphical timeline with zoom, clip table and preview with original sound, also in full screen.
- Per clip: include or exclude, view direction, zoom, view, transition.
- Drag the picture to aim; keyframes give smooth moves through your views.
- Click a group to have the camera follow it for about 12 seconds.
- Trim clips by dragging their edges or to the picture shown. Nothing is lost: footage goes to
  the clip beside it or becomes a removed part.
- Remove marked parts; undo and redo up to 50 edits.
- A new analysis keeps your manual edits.

## Export

- Flat 16:9 MP4 or MKV with H.264, H.265 or AV1 video (as far as the installed FFmpeg can encode
  them) and AAC stereo sound from the first audio track, at the source frame rate.
- Three quality levels: small file, standard, high.
- 720p, 1080p or 4K; 720p only on the command line.
- Sound is one continuous, sample-exact stream.
- Progress and cancellation; an existing file is never overwritten and nothing partial is left
  behind.

## Interface and tools

- English and German user interface.
- Command line for demo, analysis, export and [evaluation](EVALUATION.md).

## Limits

- No recognition of groups, persons or identities. Movement and texture only.
- Assumes a roughly stationary camera and a mostly level panorama.
- Following is optical flow: it can stick to the background or be taken over by someone passing
  in front.
- The panorama's rotation is not compensated between manual keyframes.
- Orbicut knows the walking direction, not faces: somebody who turns around is judged wrongly. It
  assumes that everyone passes the camera the same way for the whole film. Both this and the
  search for a quiet beginning were tried on one real film only.
- Clip boundaries are time windows, not detected events.
- No proxy files.
- Constant frame rate is assumed; variable frame rate and long-GOP seeking are not guaranteed
  frame-accurate.
- A single decoder read or detector call cannot be interrupted.
- No raw dual-fisheye stitching, HDR/10-bit or 360 metadata output. Exports carry no color
  range or color space tags, and color fidelity is unverified.
- Long-form A/V sync, a full-length export, the native desktop look and Windows/Linux are not
  validated. Detection quality on real footage has not been measured.

For orientation, one measurement on an Apple M5 Max with a 95-minute 8K source: analysis took
about 70 s; 4K export ran at about 28 frames per second.
