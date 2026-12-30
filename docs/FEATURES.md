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
- Cuts to other busy directions, wider pictures, a few close-ups, with the usual and the largest zoom of your choice, crossfade, whip pan and planet transitions, and
  tiny planet views.
- Prefers groups that arrive to groups that leave, so that faces are seen rather than backs, and
  hardly ever looks beside the street. This follows from the walking direction and can be switched
  off.
- Opening effect of the film (planet flight, fade in, none), whichever clip comes first.
- Offers to leave out a quiet beginning.
- Leaves out empty scenes of 12 seconds or more, in which the street is free and hardly anything
  moves. The app says how many; they stay in the list as removed clips. Can be switched off.
- As an option, shows people who stop right beside the camera, for example to greet the camera
  people. Mostly as an overview with both in view, up to almost a tiny planet when it is crowded,
  and now and then close up. Off by default.
- Overview as a view for every clip: far wider than a normal lens, with zoom, tilt and keyframes.
- Other clips with little movement are marked for manual review.
- Adjustable rules, for example clip length, pan speed, field of view and tilt.

## Manual editing

- Clip list with pictures, filters and a mark for reviewed clips: keep or remove each clip with one
  key.
- Timeline as a filmstrip with zoom.
- Your own default settings for the analysis of new videos.
- Preview with original sound, jumps by 30 seconds or by clip, and repeat of the selected clip. In
  full screen the controls float over the picture and hide by themselves.
- Per clip: include or exclude, view direction, zoom, view, transition.
- Mouse wheel or pinch on the picture zooms the clip shown. Drag the picture to aim; keyframes give smooth moves through your views.
- Click a group to have the camera follow it for about 12 seconds.
- Trim clips by dragging their edges or to the picture shown. Nothing is lost: footage goes to
  the clip beside it or becomes a removed part.
- Remove marked parts; undo and redo up to 50 edits.
- A new analysis keeps your manual edits.

## Export

- Flat 16:9 MP4 or MKV with H.264, H.265 or AV1 video (as far as the installed FFmpeg can encode
  them) and AAC stereo sound from the first audio track, at the source frame rate.
- Three quality levels: small file, standard, high. Each suggests a bitrate, which can be changed;
  the dialog shows the expected file size.
- 720p, 1080p or 4K; 720p only on the command line.
- Sound is one continuous, sample-exact stream.
- Progress and cancellation; an existing file is never overwritten and nothing partial is left
  behind.

## Interface and tools

- English and German user interface.
- Start page with the last eight projects; files can be dropped on it.
- After an analysis a card shows the result and leads to the clips that need checking.
- Keys for all frequent steps, listed under **?**.
- Small pictures of the last five videos are kept in the cache folder, at most 500 MB.
- Command line for demo, analysis, export and [evaluation](EVALUATION.md).

## Limits

- No recognition of groups, persons or identities. Movement and texture only.
- Assumes a roughly stationary camera and a mostly level panorama. Several recordings in one file are
  fine if the camera stood at about the same place; it may point elsewhere.
- Following is optical flow: it can stick to the background or be taken over by someone passing
  in front.
- The panorama's rotation is not compensated between manual keyframes.
- Orbicut knows the walking direction, not faces: somebody who turns around is judged wrongly. It
  assumes that everyone passes the camera the same way for the whole film. This was
  tried on two real films, the searches for a quiet beginning and for empty scenes on one. A single
  performer who passes quickly can be taken for an empty scene.
- Who stops beside the camera is recognized by the ground they hide, not as a person. Musicians who
  pass very closely are taken for visitors too, and somebody who only stretches out an arm from
  further away can be missed. Tried on one real film only.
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
