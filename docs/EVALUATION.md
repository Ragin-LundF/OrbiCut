# Evaluation

`orbicut evaluate` compares a project with manual annotations. The format is a proposal; no
interval of real footage has been annotated yet, so no quality figure exists. Acceptance
thresholds are not agreed.

## Annotation format, version 1

One JSON file per continuous interval. Store files outside media folders; they contain no
footage and no names of people. Times are source seconds of the video named in `source`.

```json
{
  "annotation_version": 1,
  "source": "parade.mp4",
  "split": "tuning",
  "start": 1800,
  "end": 1830,
  "groups": [
    {
      "id": "g01",
      "kind": "music",
      "points": [
        {"time": 1800, "yaw": 20, "half_width": 15},
        {"time": 1812.5, "yaw": 95, "half_width": 40}
      ]
    }
  ]
}
```

- `split`: `tuning` or `evaluation`. Never adjust rules or models using `evaluation` files.
  Intervals of different splits must not overlap and should not show the same group.
- `kind`: `costume`, `float`, `music` or `other`.
- `points`: at least two, strictly increasing in time. Yaw follows the project convention
  (0 = panorama center, positive right, seam at ±180). `half_width` is the angular distance
  from the group's center to its edge. Values are interpolated along the shortest arc.
- A group is present from its first to its last point. Annotate a short occlusion through;
  whether a group that
  leaves and returns keeps its ID is not decided yet.

## Metrics

Run `orbicut evaluate PROJECT ANNOTATION`; it prints JSON including detector, OpenCV
version, rules, interval and split.

- **groups**: uses the HOG person detector, a baseline that the
  analysis itself does not use. Frames are sampled every `sample_seconds`. Each angular cluster
  is matched to at most one annotated group and vice versa, closest first, if its mean angle lies within
  `half_width`. Precision, recall and F1 are pooled over all frames. Clusters on spectators
  count as false positives.
- **camera.any_group_visible**: share of 0.1 s samples, in enabled clips with at least one
  annotated group present, where the center of any group lies inside the horizontal FOV.

Not measured: whether the *intended* group is visible and unintended target switches. Both
need a persistent target identity, which does not exist yet. `null` means the metric is undefined.
