"""Profile a Tsubaki build and Metal renders. Run with the project Python."""

import argparse
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

ENTERED = time.perf_counter()


def coordinate_benchmark(mesh):
    """Compare one read/write of all XYZ values on an unlinked copy."""
    import bpy
    import numpy as np

    copy = mesh.copy()
    points = copy.vertices
    source = np.empty(3 * len(points), dtype=np.float32)
    mesh.vertices.foreach_get("co", source)
    target = source.reshape(-1, 3).copy()
    target[:, 0] *= -1
    times = {"loop": [], "bulk": []}
    try:
        for i in range(5):
            for name in ("loop", "bulk") if i % 2 else ("bulk", "loop"):
                points.foreach_set("co", source)
                start = time.perf_counter()
                if name == "loop":
                    for p in points:
                        x, y, z = p.co
                        p.co = (-x, y, z)
                else:
                    values = np.empty_like(source)
                    points.foreach_get("co", values)
                    values[::3] *= -1
                    points.foreach_set("co", values)
                times[name].append(time.perf_counter() - start)
                actual = np.empty_like(source)
                points.foreach_get("co", actual)
                if not np.array_equal(actual, target.ravel()):
                    raise RuntimeError("Coordinate mismatch")
    finally:
        bpy.data.meshes.remove(copy)
    return times


def profile():
    import bpy

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from hamr.scripts.build_avatar import _clear_scene, _export_native
    from hamr.scripts.cycles_device import configure, metal_devices
    from hamr.scripts.portrait import build_portrait

    stamp, folder, size, samples = sys.argv[sys.argv.index("--") + 1 :][:4]
    output = Path(folder)
    spec = json.loads((output / "spec.json").read_text())
    _clear_scene(bpy)
    stages = build_portrait(spec, studio=True)
    stages["startup_s"] = ENTERED - float(stamp)
    scene = bpy.context.scene
    configure(scene, "metal")
    scene.render.resolution_x = scene.render.resolution_y = int(size)
    scene.cycles.samples = int(samples)
    scene.cycles.seed = 0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_depth = "8"
    start = time.perf_counter()
    _export_native(bpy, output / "tsubaki.blend", spec, starter=True)
    stages["blend_s"] = time.perf_counter() - start
    mesh = bpy.data.meshes["Portrait"]
    report = {
        "blender": bpy.app.version_string,
        "metal": [d.name for d in metal_devices()],
        "resolution": [int(size)] * 2,
        "samples": int(samples),
        "seed": scene.cycles.seed,
        "adaptive": scene.cycles.use_adaptive_sampling,
        "gpu_denoising": scene.cycles.denoising_use_gpu,
        "vertices": len(mesh.vertices),
        "triangles": len(mesh.loop_triangles),
        "stages": stages,
        "warmup": {},
        "trials": [],
    }
    for i in range(6):
        start = time.perf_counter()
        if "FINISHED" not in bpy.ops.render.render(write_still=False):
            raise RuntimeError("Render failed")
        rendered = time.perf_counter()
        bpy.data.images["Render Result"].save_render(str(output / f"metal-{i}.png"), scene=scene)
        times = {"render_s": rendered - start, "png_s": time.perf_counter() - rendered}
        if i == 0:
            report["warmup"] = times
        else:
            report["trials"].append(times)
    report["mirror_x_s"] = coordinate_benchmark(mesh)
    (output / "results.json").write_text(json.dumps(report, indent=2))


def main():
    from hamr import Spec
    from hamr.blender_bridge.runner import resolve_blender

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--size", type=int, default=1024)
    parser.add_argument("--samples", type=int, default=32)
    args = parser.parse_args()
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    spec = Spec.from_yaml(Path(__file__).resolve().parents[1] / "examples/tsubaki.yaml")
    (folder / "spec.json").write_text(json.dumps(spec.to_dict()))
    cmd = [
        resolve_blender(),
        "-b",
        "--factory-startup",
        "--debug-cycles",
        "--python-exit-code",
        "1",
        "-P",
        str(Path(__file__).resolve()),
        "--",
    ]
    log = folder / "cycles.log"
    with log.open("w") as f:
        subprocess.run(
            [
                *cmd,
                str(time.perf_counter()),
                str(folder),
                str(args.size),
                str(args.samples),
                "--cycles-device",
                "METAL",
            ],
            stdout=f,
            stderr=subprocess.STDOUT,
            check=True,
        )
    report = json.loads((folder / "results.json").read_text())
    lines = log.read_text().splitlines()
    for label in ("Path tracing on:", "Denoising on:"):
        devices = [line for line in lines if label in line]
        if len(devices) != 6 or not all("METAL_" in line for line in devices):
            raise RuntimeError(f"Could not verify {label} Metal in {log}")
    print(report["stages"])
    for key in ("render_s", "png_s"):
        print(key, statistics.median(row[key] for row in report["trials"]))


if __name__ == "__main__":
    if "bpy" in sys.modules:
        profile()
    else:
        main()
