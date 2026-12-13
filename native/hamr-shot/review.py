"""Compare the original lake, the coupled light model and a translated camera."""

import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageStat

BINARY = Path(__file__).resolve().parent / "build/hamr-shot"


def _capture(
    out: Path, name: str, camera: str, seed: int, *, classic: bool = False
) -> dict[str, Any]:
    # Freeze both forces and align V2 to the V1 sun vector (0.204, 0.126, 1).
    args = [
        "--width",
        "512",
        "--height",
        "288",
        "--start",
        "48",
        "--count",
        "1",
        "--fps",
        "24",
        "--camera",
        camera,
        "--wind",
        "0",
        "--seed",
        str(seed),
    ]
    if not classic:
        args += [
            "--scenario",
            "lake-v2",
            "--sun-rate",
            "0",
            "--sun-azimuth",
            str(math.degrees(math.atan(0.204))),
            "--sun-altitude",
            str(math.degrees(math.atan2(0.126, math.hypot(0.204, 1)))),
            "--trace",
            "jsonl",
        ]
    result = subprocess.run(
        [BINARY, "--out", out / name, *args],
        capture_output=True,
        check=True,
        text=True,
        timeout=60,
    )
    frame = out / name / "frame-000048.ppm"
    return {
        "args": args,
        "frame": str(frame.relative_to(out)),
        "sha256": hashlib.sha256(frame.read_bytes()).hexdigest(),
        "state": None if classic else json.loads(result.stdout),
    }


def compare(out: Path, seed: int) -> dict[str, Any]:
    """Generate fresh control plates and report differences without rating artistry."""
    if not 0 <= seed < 2**32:
        raise ValueError("Seed must be a uint32")
    out.mkdir(parents=True, exist_ok=False)
    original = _capture(out, "original", "locked", seed, classic=True)
    relit = _capture(out, "relit", "locked", seed)
    alternate = _capture(out, "translated", "drift", seed)
    a, b = relit["state"], alternate["state"]
    for key in ("sample_s", "simulation_s", "sun", "direct", "normal", "tip_m"):
        if a[key] != b[key]:
            raise ValueError(f"World state drifted between cameras at {key}")
    near = b["bank_projection"][0] - a["bank_projection"][0]
    far = b["gate_projection"][0] - a["gate_projection"][0]
    if abs(near) <= abs(far) or relit["sha256"] == alternate["sha256"]:
        raise ValueError("Expected visible translation with stronger parallax at the bank")

    strip = Image.new("RGB", (3 * 512 + 6, 288), "#161724")
    for index, plate in enumerate((original, relit, alternate)):
        with Image.open(out / plate["frame"]) as frame:
            if frame.size != (512, 288) or frame.mode != "RGB":
                raise ValueError("Unexpected control plate format")
            strip.paste(frame, (515 * index, 0))
    delta = ImageChops.difference(strip.crop((0, 0, 512, 288)), strip.crop((515, 0, 1027, 288)))
    strip.save(out / "compare.png")
    delta.save(out / "difference.png")
    report = {
        "version": 1,
        "seed": seed,
        "binary_sha256": hashlib.sha256(BINARY.read_bytes()).hexdigest(),
        "plates": [original, relit, alternate],
        "mean_absolute_rgb_8bit": ImageStat.Stat(delta).mean,
        "bank_dx_px": near,
        "gate_dx_px": far,
    }
    (out / "comparison.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=7)
    options = parser.parse_args()
    print(json.dumps(compare(options.out, options.seed), indent=2))
