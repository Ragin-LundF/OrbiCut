# Development

## Setup

Python 3.12, FFmpeg and ffprobe on `PATH`. Install as in the [README](../README.md); the
environment is `.venv312`. To update dependencies deliberately:
`python -m pip install -e '.[dev]'`, run the checks and renew `requirements-lock.txt`.
In a new Git worktree create its own environment and check which source is imported:

```bash
.venv312/bin/python -c "import orbicut; print(orbicut.__file__)"
```

## Checks

```bash
.venv312/bin/pytest -q
.venv312/bin/ruff check .
.venv312/bin/ruff format --check .
.venv312/bin/python -m pip check
```

## What the tests prove, and what not

Covered: rules and project validation, schema migration and relinking; projection geometry and
the seam; shot planning, speed limit and rotation compensation; transitions and tiny planets;
tracking and playback; GUI states offscreen; export size, frame count, duration, sound and
destination protection; cancellation at every stage without leftover processes or files;
evaluation metrics on synthetic input.

Not covered: detection or group quality on real footage, long-form or perceptual A/V sync,
variable frame rate, full-length sources, native dialogs and keyboard behavior, preview speed
on your machine, Windows and Linux. Audio tests use synthetic tracks. Offscreen GUI tests are
not native desktop acceptance. Keep synthetic tests and real-data quality claims apart, and
report skipped checks.

## Contributing

- Read [AGENTS.md](../AGENTS.md); its rules apply to people and agents.
- Keep changes focused, add tests for changed behavior, run all checks.
- UI text goes through `i18n/`, in English with a German translation.
- Changed stored data needs a versioned, tested migration
  ([Project format](PROJECT_FORMAT.md)).
- Describe significant design choices in [Architecture](ARCHITECTURE.md) and behavior changes in the
  [Changelog](../CHANGELOG.md).

## Local data

Use `media/` for inputs, `models/` for explicit local weights and `runs/` for results; all are
ignored by Git. A new model needs source, version, license, checksum and an evaluation before
it is adopted. Nothing is downloaded or uploaded automatically.
