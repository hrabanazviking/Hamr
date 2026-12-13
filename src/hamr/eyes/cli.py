"""Opt-in entry point for sampled anime eye templates."""

import json
import subprocess
import sys
from pathlib import Path

from .curves import library, template


def command(args):
    try:
        if args.operation == "list":
            models, obs = library()
            for code, model in models.items():
                source = obs[code]
                print(
                    code,
                    model["kind"],
                    source["side"],
                    source["lower_state"],
                    source["name"],
                    source["title"],
                    sep="\t",
                )
            return 0
        if args.operation == "show":
            result = dict(model=template(args.id), observation=library()[1][args.id])
        elif args.operation == "atlas":
            from .atlas import atlas

            atlas(args.output, args.blink)
            result = dict(atlas=str(args.output))
        else:
            from .build import save

            result = save(args.output, args.left, args.right, args.blink, args.blender)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"eyes: {exc}", file=sys.stderr)
        return 2


def register(parsers):
    p = parsers.add_parser("eyes", help="Traceable anime eye templates and editable blink studies")
    p.set_defaults(func=command)
    sub = p.add_subparsers(dest="operation", required=True)
    sub.add_parser("list", help="IDs, category, anatomical side, lower stroke status and source")
    sub.add_parser("show", help="Inspect geometry and trace provenance").add_argument("id")
    atlas = sub.add_parser("atlas", help="Render labeled contact sheet as a new PNG")
    atlas.add_argument("output", type=Path)
    atlas.add_argument("--blink", type=float, default=0.0)
    build = sub.add_parser("build", help="Write native poses and optional editable Blender study")
    build.add_argument("output", type=Path, help="Fresh output directory")
    build.add_argument("--left", required=True, help="Anatomical left (viewer right)")
    build.add_argument("--right", help="Anatomical right. Omit for a mirrored starting point")
    build.add_argument(
        "--blink", nargs="+", type=float, default=[0.0, 0.0, 0.25, 0.68, 1.0, 0.68, 0.25, 0.0, 0.0]
    )
    build.add_argument(
        "--blender",
        action="store_true",
        help="Also build .blend and Blender recipe via local Blender",
    )
