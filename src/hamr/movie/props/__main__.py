"""CLI for completed Blender prop motion and sound cues."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from ..project import read_json
from .timeline import Scene, compile_scene
from .workflow import demo, render


def main() -> int:
    """Create a demo, inspect event ownership or render a complete scene or slice."""
    parser = argparse.ArgumentParser(prog="python -m hamr.movie.props", description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    creator = commands.add_parser("demo", help="Create a fresh local project")
    creator.add_argument("directory", type=Path)
    for name, text in (
        ("plan", "Inspect absolute poses and sample positions without rendering"),
        ("render", "Render a scene or frame interval into a new directory"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("scene", type=Path)
        if name == "render":
            command.add_argument("directory", type=Path)
        command.add_argument("--start", type=int, default=0, help="First frame (zero based)")
        command.add_argument("--count", type=int, help="Length in frames (default until end)")
    args = parser.parse_args()
    try:
        if args.action == "demo":
            result = demo(args.directory)
        elif args.action == "plan":
            cfg = Scene.model_validate(read_json(args.scene))
            result = compile_scene(cfg, args.start, args.count)
        else:
            result = render(args.scene, args.directory, args.start, args.count)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"hamr.movie.props: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
