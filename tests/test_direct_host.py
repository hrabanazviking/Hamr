"""Probe the Apple GPU and optionally exercise both compute passes around MPS."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "darwin" or not shutil.which("clang++"), reason="requires the macOS SDK"
)
hardware = pytest.mark.skipif(
    os.getenv("RUN_DIRECT_METAL") != "1", reason="set RUN_DIRECT_METAL=1 with local GPU access"
)


@pytest.fixture(scope="module")
def host(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the current source without using a cached production binary."""
    binary = tmp_path_factory.mktemp("host") / "direct"
    source = Path(__file__).resolve().parents[1] / "src/hamr/direct/host.mm"
    command = ["clang++", "-std=c++20", "-O2", "-fobjc-arc"]
    for framework in ("Foundation", "Metal", "MetalPerformanceShaders"):
        command.extend(["-framework", framework])
    subprocess.run([*command, source, "-o", binary], check=True, timeout=90)
    return binary


def test_probe(host: Path) -> None:
    """A hidden or unsupported GPU must be reported clearly without a software fallback."""
    probe = subprocess.run([host, "--probe"], text=True, capture_output=True, timeout=30)
    if probe.returncode and os.getenv("RUN_DIRECT_METAL") != "1":
        assert probe.returncode == 1 and not probe.stdout
        assert "No Metal GPU available" in probe.stderr or "Metal GPU requires" in probe.stderr
        return
    assert probe.returncode == 0, probe.stderr
    report = json.loads(probe.stdout)
    assert report["device"] and report["command_status"] == "completed"
    assert report["frames"] == 0 and report["mps"] is True
    assert report["gpu_ms"] == report["probe_gpu_ms"] > 0
    assert 0 < report["mps_neighbor"] < report["mps_center"] < 1


# Sentinels use opposite ends of the 128-float4 buffer in different kernels.
SHADER = """
#include <metal_stdlib>
using namespace metal;
kernel void traceScene(texture2d<float, access::write> hdr [[texture(0)]],
                       texture2d<float, access::write> bright [[texture(1)]],
                       constant float4 *u [[buffer(0)]], uint2 p [[thread_position_in_grid]]) {
    hdr.write(float4(0, u[0].x, 0, 1), p);
    bright.write(float4(all(p == uint2(32, 32)) ? 1.0f : 0.0f, 0, 0, 1), p);
}
kernel void finishScene(texture2d<float, access::read> hdr [[texture(0)]],
                        texture2d<float, access::read> blur [[texture(1)]],
                        texture2d<float, access::write> result [[texture(2)]],
                        constant float4 *u [[buffer(0)]], uint2 p [[thread_position_in_grid]]) {
    result.write(float4(blur.read(p).r, hdr.read(p).g, u[127].w, 1), p);
}
"""


@hardware
def test_real_passes(host: Path, tmp_path: Path) -> None:
    """Verify actual Gaussian diffusion, frame order and no overwrites on a non-tiled grid."""
    shader, params, out = tmp_path / "probe.metal", tmp_path / "params.json", tmp_path / "frames"
    shader.write_text(SHADER)
    rows = [[1, *([0] * 510), 0], [0, *([0] * 510), 1]]
    job = dict(width=65, height=64, fps=24, start=86398, count=2, sigma=1, uniforms=rows)
    params.write_text(json.dumps(job))
    args: list[Path | str] = [host, "--shader", shader, "--params", params, "--out", out]
    run = subprocess.run(args, text=True, capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    report = json.loads(run.stdout)
    assert report["frames"] == 2 and report["command_status"] == "completed"
    assert report["mps"] is True and report["gpu_ms"] > 0
    assert sorted(p.name for p in out.iterdir()) == ["frame-086398.ppm", "frame-086399.ppm"]
    saved = [p.read_bytes() for p in sorted(out.iterdir())]
    for frame, tint in zip(saved, (b"\xff\x00", b"\x00\xff"), strict=True):
        header = b"P6\n65 64\n255\n"
        assert frame.startswith(header)
        rgb = frame[len(header) :]
        assert len(rgb) == 65 * 64 * 3 and rgb[-3:] == b"\0" + tint
        center = 3 * (32 * 65 + 32)
        assert 0 < rgb[center + 3] < rgb[center] < 255
    retry = subprocess.run(args, text=True, capture_output=True, timeout=30)
    assert retry.returncode == 1 and "directory must be new" in retry.stderr
    assert saved == [p.read_bytes() for p in sorted(out.iterdir())]


@hardware
def test_bad_inputs(host: Path, tmp_path: Path) -> None:
    """Invalid data and bad kernels fail before creating a frames directory."""
    shader, params, out = tmp_path / "bad.metal", tmp_path / "params.json", tmp_path / "frames"
    shader.write_text("invalid Metal")
    base = dict(width=64, height=64, fps=24, start=0, count=1, sigma=1, uniforms=[[0] * 512])
    args: list[Path | str] = [host, "--shader", shader, "--params", params, "--out", out]
    for override, error in (
        ({"width": True}, "width"),
        ({"width": 3840, "height": 1080}, "pixel limit"),
        ({"sigma": 24.01}, "sigma"),
        ({"start": 86399, "count": 2}, "frame range"),
        ({"uniforms": [[0] * 511]}, "512 floats"),
        ({"uniforms": [[1e50] * 512]}, "uniform"),
        ({}, "MSL compilation failed"),
    ):
        params.write_text(json.dumps({**base, **override}))
        run = subprocess.run(args, text=True, capture_output=True, timeout=30)
        assert run.returncode == 1 and error in run.stderr, run.stderr
        assert not run.stdout and not out.exists()
