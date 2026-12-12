"""Compare the actual CLI paths, including process startup and file writes."""

import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from hamr.export.vrm_validator import parse_vrm_bytes

SPEC = Path(__file__).resolve().parents[1] / "examples/minimal.yaml"


def run(*args: str | Path) -> None:
    subprocess.run([sys.executable, "-m", "hamr.cli", "--quiet", *args], check=True)


def benchmark(root: Path, count: int = 32, repeats: int = 5) -> None:
    colors = [f"{(i * 0x9E3779) % 0x1000000:06x}" for i in range(1, count + 1)]
    source = SPEC.read_text()
    specs = [root / f"{c}.yaml" for c in colors]
    for path, color in zip(specs, colors, strict=True):
        path.write_text(source.replace("#4A2E14", "#" + color))
    run("build", SPEC, "--base", "builtin", "-o", root)
    base = root / "quick_avatar.vrm"
    full, fast = [], []
    for trial in range(repeats):
        out = root / str(trial)
        for mode in (trial % 2, 1 - trial % 2):
            start = time.perf_counter()
            if mode == 0:
                for spec in specs:
                    run("build", spec, "--base", "builtin", "-o", out / spec.stem)
                full.append(time.perf_counter() - start)
            else:
                run("variants", base, "Hair", *colors, "-o", out)
                fast.append(time.perf_counter() - start)
        seen = set()
        for color in colors:
            reference = (out / color / base.name).read_bytes()
            variant = (out / f"quick_avatar_hair_{color}.vrm").read_bytes()
            if parse_vrm_bytes(reference) != parse_vrm_bytes(variant):
                raise ValueError(f"Different model for {color}")
            if reference[reference.index(b"BIN\0") :] != variant[variant.index(b"BIN\0") :]:
                raise ValueError(f"Different binary buffer for {color}")
            hair = next(m for m in parse_vrm_bytes(variant)["materials"] if m["name"] == "Hair")
            seen.add(tuple(hair["pbrMetallicRoughness"]["baseColorFactor"]))
        if len(seen) != count:
            raise ValueError("Expected distinct hair colors")
        print(f"{count} verified VRMs: {full[-1]:.4f}s full, {fast[-1]:.4f}s variants", flush=True)
    print(f"Median ratio: {statistics.median(full) / statistics.median(fast):.1f}x")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        benchmark(Path(folder))
