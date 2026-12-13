"""Local scene processing and reference diagnosis."""

import json
import subprocess
import tempfile
from pathlib import Path

from hamr.blender_bridge.runner import resolve_blender
from hamr.costume.schema import check
from hamr.movie.project import fingerprint, read_json, sha256
from hamr.production.records import save

from .schema import Compare, Detail
from .trace import compare


def register(sub):
    p = sub.add_parser("detail", help="Fit a local face, dress fabric or compare registered traces")
    ops = p.add_subparsers(dest="operation", required=True)
    for name in ("build", "verify", "compare", "schema"):
        op = ops.add_parser(name)
        op.set_defaults(func=main)
        if name == "schema":
            op.add_argument("kind", choices=["detail", "trace"])
        else:
            op.add_argument("recipe", type=Path)
            if name != "compare":
                op.add_argument("--scene", type=Path, required=True)
                op.add_argument("--out", type=Path, required=True)


def run(scene, doc, work, build):
    req = dict(scene=str(scene), doc=doc, build=build)
    save(work / "request.json", req)
    cmd = [
        resolve_blender(),
        "-b",
        "--factory-startup",
        "--disable-autoexec",
        "-t",
        "2",
        "--python-exit-code",
        "1",
        "-P",
        str(Path(__file__).with_name("worker.py")),
        "--",
        str(work / "request.json"),
    ]
    with (work / "worker.log").open("x") as log:
        r = subprocess.run(cmd, cwd=work, timeout=200, stdout=log, stderr=subprocess.STDOUT)
    check(r.returncode == 0, "Blender error: " + (work / "worker.log").read_text()[-1000:])
    return read_json(work / "observed.json")


def execute(a):
    if a.operation == "schema":
        return (Detail if a.kind == "detail" else Compare).model_json_schema()
    raw = read_json(a.recipe)
    if a.operation == "compare":
        return compare(Compare.model_validate(raw), a.recipe.resolve().parent)
    doc = Detail.model_validate(raw).model_dump()
    # Keep fingerprints of existing v1 documents without the optional bridge treatment.
    if doc["portrait"] and doc["portrait"]["bridge_ipd"] is None:
        del doc["portrait"]["bridge_ipd"]
    src = a.scene.resolve(strict=True)
    check(src.suffix == ".blend" and sha256(src) == doc["source_sha256"], "source hash mismatch")
    out = a.out.resolve()
    target = out / "result.blend"
    if a.operation == "build":
        check(not out.exists(), "choose a fresh destination")
        out.parent.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            work = Path(tmp) / "scene"
            work.mkdir()
            save(work / "resolved.json", doc)
            observed = run(src, doc, work, True)
            check(sha256(src) == doc["source_sha256"], "source changed during build")
            stamp = dict(
                recipe=fingerprint(doc),
                result=sha256(work / "result.blend"),
                observation=fingerprint(observed),
            )
            save(work / "evidence.json", stamp)
            work.rename(out)
    else:
        observed = read_json(out / "observed.json")
        stamp = read_json(out / "evidence.json")
        check(
            read_json(out / "resolved.json") == doc
            and stamp
            == dict(
                recipe=fingerprint(doc), result=sha256(target), observation=fingerprint(observed)
            ),
            "stale detail evidence",
        )
        with tempfile.TemporaryDirectory() as tmp:
            reopened = run(target, doc, Path(tmp), False)
        check(reopened["saved"] == observed["saved"], "reopened scene mismatch")
    return dict(
        operation=a.operation,
        path=str(target),
        **stamp,
        curves=observed["saved"]["fibres"],
        affected=observed["saved"]["surfaces"],
        verified=True,
    )


def main(args):
    try:
        result = execute(args)
    except (ValueError, TypeError, OSError, KeyError, subprocess.SubprocessError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, indent=2, allow_nan=False, ensure_ascii=False))
    return 1 if result.get("repair") or result.get("unassessed") or result.get("unmatched") else 0
