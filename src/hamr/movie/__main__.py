"""JSON CLI for individual producers, reviewers and edit workers."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from . import audio
from .handoff import handoff
from .project import Imported, Project, TimedObservation, read_json, sha256
from .recipes import prompts
from .workflow import session


def demo(template: Path, directory: Path, character: Path) -> dict[str, str]:
    project = Project.model_validate(read_json(template))
    if (
        project.master != "master.wav"
        or project.stems != {"pulse": "pulse.wav", "melody": "melody.wav"}
        or project.character.spec != "character.yaml"
        or project.rate != 48000
        or project.sample(project.shots[-1].end) != 96000
        or any(isinstance(s.source, Imported) for s in project.shots)
    ):
        raise ValueError("Use a two-second Hamr movie demo template")
    if not character.is_file():
        raise ValueError(f"Missing character: {character}")
    directory.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(character, directory / "character.yaml")
    audio.demo_score(directory)
    destination = directory / "movie.json"
    shutil.copyfile(template, destination)
    return {"project": str(destination.resolve())}


def evidence(args: argparse.Namespace) -> dict[str, Any]:
    report = read_json(args.report)
    if report.get("schema") != "hamr.reference_video.v1":
        raise ValueError("Expected a hamr.reference_video.v1 report")
    digest = sha256(args.source)
    if report["source"]["sha256"] != digest:
        raise ValueError("Reference does not match the analyzed source")
    selected = [s for s in report["shots"] if s["id"] == args.shot]
    if len(selected) != 1:
        raise ValueError("Expected exactly one matching reference shot")
    shot = selected[0]
    return TimedObservation(
        sha256=digest,
        shot=args.shot,
        time_base=report["measured"]["video"]["time_base"],
        start_pts=shot["start_pts"],
        end_pts=shot["end_pts"],
        reviewer=args.by,
        observation=args.note,
    ).model_dump()


def parse() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m hamr.movie", description="Plan, render and review an audio-first Hamr cut."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("demo", help="Create a fresh two-second project and score")
    init.add_argument("template", type=Path)
    init.add_argument("directory", type=Path)
    init.add_argument("--character", required=True, type=Path)
    observe = sub.add_parser("evidence", help="Link a reviewed reference window to a recipe")
    observe.add_argument("report", type=Path)
    observe.add_argument("source", type=Path)
    observe.add_argument("shot")
    observe.add_argument("--by", required=True)
    observe.add_argument("--note", required=True)
    prompt = sub.add_parser(
        "prompt", help="Compile a manifest to shot directions without rendering"
    )
    prompt.add_argument("project", type=Path)
    prompt.add_argument("--shot")
    align = sub.add_parser("align", help="Measure lag of an audition WAV against a reference WAV")
    align.add_argument("reference", type=Path)
    align.add_argument("observed", type=Path)
    diagnostics = sub.add_parser("diagnose", help="Measure a local MOV or MP4 without grading")
    diagnostics.add_argument("clip", type=Path)
    diagnostics.add_argument(
        "--allow-no-audio",
        action="store_true",
        help="Inspect a silent reference only. Cannot waive release audio.",
    )
    orbit = sub.add_parser("nine-view", help="Check a portrait orbit and draft its evidence")
    orbit.add_argument("root", type=Path, help="Project directory")
    orbit.add_argument("report", type=Path, help="cameras.json relative to the project directory")
    orbit.add_argument("scene", type=Path, help="Rebuilt scene relative to the project directory")
    checklist = sub.add_parser("checklist", help="Print a capture and review recipe")
    checklist.add_argument("recipe", choices=["portrait_motion"])
    for command, help_text in [
        ("plan", "Pin inputs, prepare audio and report jobs and QC"),
        ("render", "Run missing local shots only, or ingest pinned clips"),
        ("review", "Decide on one exact candidate"),
        ("handoff", "Package approved local motion, stills and exact audio for a shot"),
        ("rehearse", "Stage a release candidate and a blank independent review form"),
        ("assemble", "Export an accepted cut or verify a cached export"),
        ("verify", "Recheck the current registered cut"),
    ]:
        child = sub.add_parser(command, help=help_text)
        child.add_argument("project", type=Path)
        if command == "assemble":
            child.add_argument("--review", type=Path, help="Independent release review JSON")
        if command == "render":
            child.add_argument("--shot")
            child.add_argument("--retry", action="store_true", help="Retry a failed job explicitly")
        if command in ("review", "handoff"):
            child.add_argument("shot")
        if command == "review":
            child.add_argument("decision", choices=("accept", "reject"))
            child.add_argument("--candidate", required=True, help="Full token printed by plan")
            child.add_argument("--by", required=True)
            child.add_argument("--note", required=True)
            child.add_argument(
                "--frame", type=int, help="Local witness frame, required for recipes"
            )
    return parser.parse_args()


def run(args: argparse.Namespace) -> dict[str, Any]:
    if args.command == "demo":
        return demo(args.template, args.directory, args.character)
    if args.command == "evidence":
        return evidence(args)
    if args.command == "prompt":
        return prompts(Project.model_validate(read_json(args.project)), args.shot)
    if args.command == "align":
        return audio.alignment(args.reference, args.observed)
    if args.command == "diagnose":
        from .diagnostics import diagnose

        return diagnose(args.clip, require_audio=not args.allow_no_audio)
    if args.command == "nine-view":
        from .orbit import orbit

        return orbit(args.root, args.report, args.scene)
    if args.command == "checklist":
        from .portrait_review import portrait_recipe

        return portrait_recipe()
    with session(args.project) as movie:
        if args.command == "rehearse":
            from .release import rehearse

            return rehearse(movie)
        if args.command == "plan":
            return movie.summary()
        if args.command == "render":
            return movie.generate(args.shot, args.retry)
        if args.command == "handoff":
            return handoff(movie, args.shot)
        if args.command == "review":
            return movie.review(
                args.shot, args.candidate, args.decision, args.by, args.note, args.frame
            )
        return movie.finish(
            verify_only=args.command == "verify", report=getattr(args, "review", None)
        )


def main() -> int:
    try:
        print(json.dumps(run(parse()), indent=2, ensure_ascii=False))
    except (ValueError, OSError, subprocess.SubprocessError, KeyError, TypeError) as exc:
        print(f"hamr.movie: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
