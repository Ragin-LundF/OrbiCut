import argparse
import subprocess

import cv2

from orbicut.analysis.analyze import analyze
from orbicut.analysis.evaluation import Annotation, evaluate
from orbicut.analysis.people import PeopleDetector
from orbicut.demo import create_demo
from orbicut.gui.app import launch
from orbicut.media.export import CODECS, QUALITIES, SIZES, export
from orbicut.media.source import check_source
from orbicut.project.model import Rules
from orbicut.project.storage import load_project, save_project


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Orbicut local 360 editor")
    sub = parser.add_subparsers(dest="command")
    demo = sub.add_parser("demo")
    demo.add_argument("output")
    analysis = sub.add_parser("analyze")
    analysis.add_argument("source")
    analysis.add_argument("project")
    analysis.add_argument("--rules", help="JSON rule file")
    render = sub.add_parser("export")
    render.add_argument("project")
    render.add_argument("output", help="new file ending in .mp4 or .mkv")
    render.add_argument("--size", choices=SIZES, default="720p")
    render.add_argument("--codec", choices=CODECS, default="h264")
    render.add_argument("--quality", choices=QUALITIES, default="standard")
    evaluation = sub.add_parser("evaluate", help="measure a project against annotations")
    evaluation.add_argument("project")
    evaluation.add_argument("annotation")
    sub.add_parser("gui")
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            from pathlib import Path

            if Path(args.output).exists():
                raise ValueError("The demo file already exists")
            create_demo(args.output)
        elif args.command == "analyze":
            import json
            from pathlib import Path

            rules = Rules(**json.loads(Path(args.rules).read_text())) if args.rules else Rules()
            save_project(analyze(args.source, rules), args.project)
        elif args.command == "export":
            project = load_project(args.project)
            check_source(project)
            export(
                project,
                args.output,
                *SIZES[args.size],
                codec=args.codec,
                quality=args.quality,
            )
        elif args.command == "evaluate":
            import json

            project = load_project(args.project)
            check_source(project)
            report = evaluate(project, Annotation.load(args.annotation), PeopleDetector())
            print(json.dumps(report, indent=2))
        else:
            launch()
    except KeyboardInterrupt:
        parser.exit(130, "Orbicut: Cancelled\n")
    except (
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        OSError,
        subprocess.SubprocessError,
        cv2.error,
    ) as exc:
        parser.exit(1, f"Orbicut: {exc}\n")
