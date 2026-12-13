"""Register, select and reproduce isolated, local Blender character assets."""

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image
from pydantic import ValidationError

from hamr.blender_bridge.runner import resolve_blender
from hamr.costume.schema import check
from hamr.movie.project import fingerprint, read_json, sha256
from hamr.production.records import save

from .schema import Asset, Fit


def register(sub):
    pars = sub.add_parser("master", help="Register and fit reusable, pinned local body masters")
    ops = pars.add_subparsers(dest="operation", required=True)
    for op in ("register", "list", "fit", "verify", "schema"):
        p = ops.add_parser(op)
        p.set_defaults(func=main)
        if op == "schema":
            p.add_argument("kind", choices=["asset", "fit"])
            continue
        p.add_argument("--library", type=Path, required=True)
        if op == "register":
            p.add_argument("descriptor", type=Path)
            p.add_argument("--scene", type=Path, required=True)
        if op in {"fit", "verify"}:
            p.add_argument("recipe", type=Path)
            p.add_argument("--out", type=Path, required=True)


def source_digest(path):
    check(path.is_file() and 0 < path.stat().st_size <= 536870912, "invalid local master size")
    return sha256(path)


def select(library, choice):
    root = library / choice.id / choice.revision
    check(
        root.resolve().is_relative_to(library) and (root / "asset.json").is_file(), "unknown master"
    )
    asset = Asset.model_validate(read_json(root / "asset.json"))
    check(
        asset.id == choice.id
        and asset.revision == choice.revision
        and fingerprint(asset.document()) == choice.pin,
        "master descriptor or revision changed",
    )
    scene = root / "master.blend"
    check(
        not scene.is_symlink() and source_digest(scene) == asset.source_sha256,
        "master file hash mismatch",
    )
    return asset, scene


def runner(src, work, asset, fit=None):
    worker = Path(__file__).with_name("worker.py")
    req = dict(asset=asset.document(), source=str(src), fit=fit.model_dump() if fit else None)
    save(work / "input.json", req)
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
        str(worker),
        "--",
        str(work / "input.json"),
    ]
    with (work / "blender.log").open("x") as log:
        proc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=240, cwd=work)
    if proc.returncode:
        raise ValueError(
            "Blender master inspection failed: " + (work / "blender.log").read_text()[-800:]
        )
    check(source_digest(src) == asset.source_sha256, "source changed during processing")
    return read_json(work / "observed.json")


def execute(args):
    op = args.operation
    if op == "schema":
        return (Asset if args.kind == "asset" else Fit).model_json_schema()
    lib = args.library.resolve()
    if op == "list":
        check(lib.is_dir(), "unknown library")
        rows = []
        for file in sorted(lib.glob("*/*/asset.json")):
            row = Asset.model_validate(read_json(file))
            rows.append(
                dict(
                    id=row.id,
                    revision=row.revision,
                    pin=fingerprint(row.document()),
                    controls=[c.name for c in row.controls],
                    license=row.license,
                )
            )
        return {"masters": rows}
    if op == "register":
        asset = Asset.model_validate(read_json(args.descriptor))
        src = args.scene.resolve(strict=True)
        check(
            src.suffix == ".blend" and source_digest(src) == asset.source_sha256,
            "invalid .blend source or SHA-256",
        )
        out = lib / asset.id / asset.revision
        check(
            out.resolve().is_relative_to(lib) and not out.exists(),
            "revision exists or is outside library",
        )
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            work = Path(tmp) / "registration"
            work.mkdir()
            scene = work / "master.blend"
            shutil.copyfile(src, scene)
            check(source_digest(scene) == asset.source_sha256, "master copy changed")
            data = runner(scene, work, asset)
            save(work / "asset.json", asset.document())
            work.rename(out)
        return dict(
            id=asset.id,
            revision=asset.revision,
            pin=fingerprint(asset.document()),
            sha256=asset.source_sha256,
            rig=data["rig"],
            meshes=data["meshes"],
        )
    recipe = Fit.model_validate(read_json(args.recipe))
    asset, src = select(lib, recipe.master)
    recipe.validate_for(asset)
    if recipe.reference:
        ref = recipe.reference
        with Image.open(ref.image.local(args.recipe.resolve().parent)) as im:
            w, h = im.size
            check(
                max(w, h) <= 8192 and all(0 <= m.xy[0] < w and 0 <= m.xy[1] < h for m in ref.marks),
                "invalid reference dimensions or landmark",
            )
            im.verify()
        size = [w, h]
    else:
        size = None
    out = args.out.resolve()
    check(not out.is_relative_to(lib), "keep generated variants outside the master library")
    params = dict(document=recipe.model_dump(), size=size)
    if op == "fit":
        check(not out.exists(), "choose a new output directory")
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            work = Path(tmp) / "candidate"
            work.mkdir()
            save(work / "resolved.json", params)
            actual = runner(src, work, asset, recipe)
            check(
                actual["invariants"] == read_json(src.parent / "observed.json")["invariants"],
                "master structure differs from registered inspection",
            )
            report = dict(
                parameters=fingerprint(params),
                master=asset.source_sha256,
                blend=sha256(work / "result.blend"),
                observed=actual,
            )
            save(work / "report.json", report)
            work.rename(out)
    else:
        report = read_json(out / "report.json")
        check(
            read_json(out / "resolved.json") == params
            and report["parameters"] == fingerprint(params),
            "stale recipe",
        )
        check(
            report["master"] == asset.source_sha256
            and report["blend"] == sha256(out / "result.blend"),
            "stale asset or result",
        )
        expected = report["observed"]
        registered = read_json(src.parent / "observed.json")
        check(expected == read_json(out / "observed.json"), "saved observation report mismatch")
        check(expected["before"] == registered["evaluated"], "stale baseline geometry")
        with tempfile.TemporaryDirectory() as tmp:
            got = runner_reopen(out / "result.blend", Path(tmp), asset, params)
        check(
            got["invariants"] == registered["invariants"],
            "topology, UVs, rig or weights changed",
        )
        for field in ("invariants", "evaluated", "landmarks", "key_values"):
            check(got[field] == expected[field], f"saved {field} mismatch")
    data = report["observed"]
    return dict(
        operation=op,
        result=str(out / "result.blend"),
        geometry=data["evaluated"],
        changed=data["changed"],
        landmarks=data["landmarks"],
        integrity=True,
    )


def runner_reopen(scene, work, asset, params):
    """Reopen the completed file, never mutate the registered copy."""
    save(work / "resolved.json", params)
    saved = asset.model_copy(update={"source_sha256": source_digest(scene)})
    return runner(scene, work, saved)


def main(args: argparse.Namespace):
    try:
        result = execute(args)
    except (
        ValueError,
        ValidationError,
        KeyError,
        TypeError,
        OSError,
        subprocess.SubprocessError,
    ) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0
