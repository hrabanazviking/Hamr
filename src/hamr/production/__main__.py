"""Headless Nocturne production, inspection and repair."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from hamr.movie.project import read_json

from .pipeline import run, sources
from .records import create, locked, save, state, validate_review


def dispatch(args: argparse.Namespace) -> dict[str, Any]:
    root = args.directory.resolve()
    if args.command == "init":
        return create(root)
    if args.command == "run":
        return run(root, args.one)
    if args.command == "polish":
        return run(root, note=args.note)
    if args.command == "compare":
        from .comparison import compare_takes

        return compare_takes(root, args.first, args.second, args.out, blind=args.blind)
    if args.command == "finish":
        from .film import finish

        return finish(root)
    result = state(root, getattr(args, "pin", None))
    if args.command in ("verify", "review"):
        if result["status"] == "unrendered":
            raise ValueError("No evidence to verify")
        latest = root / result["iteration"]
        if sources() != read_json(latest / "request.json")["source"]:
            raise ValueError("Source differs from this production run")
        film = root / (result["iteration"] + "-film")
        if film.exists():
            from .film import prove

            if prove(film, locked(root), recheck=True) != read_json(film / "motion.json"):
                raise ValueError("Motion proof changed on re-decode")
            result["decoded_frames"] = 60
        result["integrity"] = "verified"
    if args.command == "review":
        if result["status"] != "awaiting_independent_review":
            raise ValueError("A new technical and motion proof is required")
        opinion = validate_review(
            read_json(args.file), result["evidence"], locked(root)["producer"]
        )
        save(root / (result["iteration"] + "-review.json"), opinion.model_dump())
        return state(root)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m hamr.production", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in {
        "init": "Freeze original design plates, gates and camera locks",
        "run": "Fit and re-render until a veto needs inspection or fit is complete",
        "compare": "Pair sealed stills under identical cameras with optional blind labels",
        "polish": "Apply the atelier finish after a visual diagnosis",
        "finish": "Render and decode a silent proof from the saved scene",
        "status": "Show each review state",
        "verify": "Check evidence integrity, independent of artistic approval",
        "review": "Bind an external assessment to the current proof",
    }.items():
        command = commands.add_parser(name, help=help_text)
        command.add_argument("directory", type=Path)
        if name == "run":
            command.add_argument("--one", action="store_true", help="Stop after one new render")
        if name == "compare":
            command.add_argument("first")
            command.add_argument("second")
            command.add_argument("out", type=Path)
            command.add_argument("--blind", action="store_true")
        if name == "polish":
            command.add_argument("--note", required=True)
        if name == "verify":
            command.add_argument("--pin", help="Externally retained reference SHA-256")
        if name == "review":
            command.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        result = dispatch(args)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        ArithmeticError,
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        print(f"production stopped: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
