"""User entry point. Lock before authoring, seal after capture, recompute before review."""

import json
import subprocess
import tempfile
from pathlib import Path

from hamr.blender_bridge.runner import resolve_blender
from hamr.movie.project import fingerprint, read_json, sha256
from hamr.production import records

from .analysis import Result, Review, inspect, judge
from .route import plan
from .schema import Brief, check, load


def register(sub):
    cmd = sub.add_parser("costume", help="Plan, capture and verify reference-locked costume work")
    ops = cmd.add_subparsers(dest="operation", required=True)
    for name in ["validate", "plan", "capture", "verify", "schema"]:
        p = ops.add_parser(name)
        p.set_defaults(func=main)
        if name == "schema":
            p.add_argument("kind", choices=["brief", "report", "review"])
            continue
        p.add_argument("manifest", type=Path)
        if name in ("capture", "verify"):
            p.add_argument("--scene", type=Path, required=True)
            p.add_argument("--out", type=Path, required=True)
            p.add_argument("--pin", required=True)
        if name == "capture":
            p.add_argument("--stage", choices=["fit", "audit"], default="fit")
        if name == "verify":
            p.add_argument("--receipt", required=True)
            p.add_argument("--review", type=Path)


def tools_pin():
    base = Path(__file__).parent
    return fingerprint(
        {
            f.name: sha256(f)
            for f in [*base.glob("*.py"), base.parent / "production" / "contours.py"]
        }
    )


def run(args):
    if args.operation == "schema":
        return {"brief": Brief, "review": Review, "report": Result}[
            args.kind
        ].model_json_schema(), 0
    spec, pin, sizes = load(args.manifest)
    if args.operation == "validate":
        return dict(pin=pin, views=sizes, parts=len(spec.parts)), 0
    if args.operation == "plan":
        return plan(spec, pin), 0
    check(pin == args.pin, "reference lock changed")
    folder = args.out.absolute()
    check(
        not folder.suffix and not folder.is_symlink(),
        "use a simple evidence directory name without extension",
    )
    scene = args.scene.resolve(strict=True)
    check(scene.suffix.lower() == ".blend", "expected a saved .blend")
    src = args.manifest.resolve().parent
    prior = fingerprint(dict(manifest=pin, scene=sha256(scene), code=tools_pin()))
    request = dict(
        spec=spec.model_dump(), sizes=sizes, scene=sha256(scene), manifest=pin, code=tools_pin()
    )
    if args.operation == "capture":
        check(not folder.with_suffix(".pin").exists(), "existing receipt, choose a new revision")
        folder.mkdir(parents=True, exist_ok=False)
        request["stage"] = args.stage
        records.save(folder / "request.json", request)
        cmd = [
            resolve_blender(),
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "2",
            "--python-exit-code",
            "1",
            "--python",
            str(Path(__file__).with_name("sample.py")),
            "--",
            str(folder / "request.json"),
            str(scene),
            str(folder),
        ]
        with (folder / "blender.log").open("x") as log:
            result = subprocess.run(
                cmd, cwd=folder, stdout=log, stderr=subprocess.STDOUT, timeout=360
            )
        check(result.returncode == 0, f"Blender capture failed, see {folder / 'blender.log'}")
        check(
            sha256(scene) == request["scene"]
            and load(args.manifest)[1] == pin
            and tools_pin() == request["code"],
            "inputs changed during capture",
        )
        report = inspect(spec, src, folder, folder)
        records.save(folder / "report.json", report.model_dump())
        receipt = records.seal(folder, prior)
    else:
        receipt = records.check(folder, prior, {"samples.json", "report.json", "request.json"})
        check(receipt == args.receipt, "wrong evidence receipt")
        got = read_json(folder / "request.json")
        check(got == dict(request, stage=got.get("stage")), "stale scene, code or manifest")
        with tempfile.TemporaryDirectory() as tmp:
            report = inspect(spec, src, folder, Path(tmp))
            check(read_json(folder / "report.json") == report.model_dump(), "stale scores")
            for f in Path(tmp).iterdir():
                check(sha256(f) == sha256(folder / f.name), "stale overlay or crop")
    answer = dict(
        status=report.status,
        technical=report.technical,
        matched=report.matched,
        pin=pin,
        receipt=receipt,
        report=str(folder / "report.json"),
        release=False,
        repair=[i.model_dump() for i in report.issues],
        limitations=report.limits,
    )
    if args.operation == "verify" and args.review:
        review = judge(args.review, spec, receipt, report)
        answer.update(review)
        answer["status"] = "approved" if review["release"] else "blocked"
        return answer, 0 if review["release"] else 1
    return answer, 1 if report.issues else 0


def main(args):
    try:
        output, status = run(args)
    except (
        ValueError,
        OSError,
        subprocess.SubprocessError,
        KeyError,
        IndexError,
        TypeError,
    ) as exc:
        output, status = {"error": str(exc), "release": False}, 2
    print(json.dumps(output, ensure_ascii=False, allow_nan=False, indent=None if args.quiet else 2))
    return status
