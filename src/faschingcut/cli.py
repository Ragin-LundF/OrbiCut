import argparse
import subprocess

import cv2

from faschingcut.demo import create_demo
from faschingcut.domain import Project, Rules
from faschingcut.export import export
from faschingcut.pipeline import analyze


def main():
    parser = argparse.ArgumentParser(description="FaschingCut local 360 editor")
    sub = parser.add_subparsers(dest="command")
    demo = sub.add_parser("demo")
    demo.add_argument("output")
    analysis = sub.add_parser("analyze")
    analysis.add_argument("source")
    analysis.add_argument("project")
    analysis.add_argument("--rules", help="JSON rule file")
    render = sub.add_parser("export")
    render.add_argument("project")
    render.add_argument("output")
    sub.add_parser("gui")
    args = parser.parse_args()
    try:
        if args.command == "demo":
            from pathlib import Path

            if Path(args.output).exists():
                raise ValueError("Demoziel existiert bereits")
            create_demo(args.output)
        elif args.command == "analyze":
            import json
            from pathlib import Path

            rules = Rules(**json.loads(Path(args.rules).read_text())) if args.rules else Rules()
            analyze(args.source, rules).save(args.project)
        elif args.command == "export":
            export(Project.load(args.project), args.output)
        else:
            from faschingcut.gui import launch

            launch()
    except (
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        OSError,
        subprocess.SubprocessError,
        cv2.error,
    ) as exc:
        parser.exit(1, f"FaschingCut: {exc}\n")
