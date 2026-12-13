"""Astrally direct production subcommands. Defer engine imports until invoked."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def register(sub: argparse._SubParsersAction[Any]) -> None:
    group = sub.add_parser("direct", help="Render authored shots or compare Metal and Cycles takes")
    ops = group.add_subparsers(dest="operation", required=True)
    produce = ops.add_parser("render", help="Render an authored shot as PNG frames and H.264")
    produce.set_defaults(func=main)
    produce.add_argument("recipe", type=Path)
    produce.add_argument("out", type=Path)
    produce.add_argument(
        "--backend", choices=("metal", "blender"), help="Pin the recipe backend (default blender)"
    )
    audit = ops.add_parser(
        "check-render", help="Recheck inputs, device evidence, frames and decoded movie"
    )
    audit.set_defaults(func=main)
    audit.add_argument("run", type=Path)
    schema = ops.add_parser("render-schema", help="Show the authored shot contract")
    schema.set_defaults(func=main)
    pair = ops.add_parser(
        "compare-renders", help="Compare two independent shots against one art brief"
    )
    pair.set_defaults(func=main)
    pair.add_argument("metal", type=Path)
    pair.add_argument("blender", type=Path)
    pair.add_argument("out", type=Path)
    pair.add_argument("--assessment", type=Path)
    actor = ops.add_parser(
        "character", help="Compare evaluated character geometry on native Metal and Cycles Metal"
    )
    actor.set_defaults(func=main)
    actor.add_argument("stage", choices=["export", "metal", "cycles", "verify"])
    actor.add_argument("run", type=Path)
    actor.add_argument("--scene", type=Path)
    actor.add_argument("--recipe", type=Path)
    for name in ("init", "schema", "probe", "mock", "decide", "finish", "verify"):
        op = ops.add_parser(name)
        op.set_defaults(func=main)
        if name == "init":
            op.add_argument("out", type=Path)
        if name == "mock":
            op.add_argument("scene", type=Path)
            op.add_argument("out", type=Path)
            op.add_argument(
                "--only",
                choices=["metal", "cycles"],
                help="Isolated diagnostic. Ineligible for selection.",
            )
        if name in {"decide", "finish", "verify"}:
            op.add_argument("run", type=Path)
        if name == "decide":
            op.add_argument("assessment", type=Path)


def main(args: argparse.Namespace) -> int:
    from . import workflow
    from .backends import native, save
    from .scene import Scene, example

    try:
        op = args.operation
        result: dict[str, Any]
        if op in {"render", "render-schema", "check-render", "compare-renders"}:
            from . import shot

            result = shot.command(args)
        elif op == "character":
            from .character import run

            result = run(args)
        elif op == "init":
            args.out.mkdir(parents=True, exist_ok=False)
            save(args.out / "scene.json", example().model_dump())
            result = {"scene": str(args.out / "scene.json")}
        elif op == "schema":
            result = {
                "scene": Scene.model_json_schema(),
                "review": workflow.Review.model_json_schema(),
            }
        elif op == "probe":
            result = native()
        elif op == "mock":
            result = workflow.mock(args.scene.resolve(), args.out.resolve(), args.only)
        elif op == "decide":
            result = workflow.decide(args.run.resolve(), args.assessment.resolve())
        elif op == "finish":
            result = workflow.finish(args.run.resolve())
        else:
            result = workflow.verify(args.run.resolve())
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (
        OSError,
        ValueError,
        RuntimeError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ) as exc:
        print(f"astrally direct: {exc}", file=sys.stderr)
        return 1
