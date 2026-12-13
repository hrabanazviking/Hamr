"""Test adapter failures using a fixture and optionally verify a local C++ build."""

import json
import os
import shutil
import sys
import wave
from pathlib import Path
from typing import Any, TypedDict

import pytest

from hamr.movie import native
from hamr.movie.media import inspect_clip


class _Video(TypedDict):
    frames: int
    fps: int
    width: int
    height: int


class _Shot(_Video):
    start: int
    seed: int


class _Controls(TypedDict):
    camera: str
    wind: float
    yaw: float
    pitch: float
    fov: float


VIDEO: _Video = dict(frames=3, fps=24, width=96, height=64)
SHOT: _Shot = dict(start=41, seed=123, **VIDEO)
CONTROLS: _Controls = dict(camera="drift", wind=2.0, yaw=-20.0, pitch=10.0, fov=70.0)


@pytest.fixture
def fixture_binary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stand in for the renderer with a strict executable that can inject bad frames."""
    binary = (tmp_path / "fixture hamr-shot").resolve()
    monkeypatch.setattr(native, "_BINARY", binary)
    script = r"""
import os
import sys
from pathlib import Path

assert sys.argv[1] == "--out"
folder = Path(sys.argv[2])
assert folder.parent == Path.cwd()
assert sys.argv[3:15] == ["--start", "41", "--count", "3", "--fps", "24",
                          "--width", "96", "--height", "64", "--seed", "123"]
controls = ["--camera", "locked", "--wind", "1.0", "--yaw", "0.0",
            "--pitch", "-2.0", "--fov", "38.0"]
if os.environ.get("HAMR_FIXTURE_CONTROLS"):
    controls = ["--camera", "drift", "--wind", "2.0", "--yaw", "-20.0",
                "--pitch", "10.0", "--fov", "70.0"]
assert sys.argv[15:] == controls
fault = os.environ.get("HAMR_FIXTURE_FAULT")
if fault == "exit":
    sys.exit("fixture failed")
folder.mkdir()
for idx in range(41, 44):
    path = folder / ("frame-%06d.ppm" % idx)
    if idx == 42 and fault == "skip":
        continue
    if idx == 42 and fault == "link":
        path.symlink_to("frame-000041.ppm")
        continue
    if idx == 42 and fault == "shift":
        path = folder / "frame-000044.ppm"
    w = 94 if idx == 42 and fault == "size" else 96
    payload = (f"P6\n{w} 64\n255\n".encode() + bytes([50 * (idx - 40), 89, 147]) * w * 64)
    path.write_bytes(payload[:-1] if idx == 42 and fault == "truncated" else payload)
if fault == "extra":
    (folder / "frame-000044.ppm").write_bytes(payload)
"""
    # A direct shebang stops at the first space in the checkout's Python path.
    interpreter = Path(sys.executable)
    monkeypatch.setenv("PATH", str(interpreter.parent), prepend=os.pathsep)
    binary.write_text(f"#!/usr/bin/env {interpreter.name}\n{script}")
    binary.chmod(0o700)
    return binary


def test_binary_path_is_fixed_and_requires_a_regular_executable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    binary = (tmp_path / "build" / "hamr-shot").resolve()
    binary.parent.mkdir()
    other = tmp_path / "hamr-shot"
    other.write_text("fixture")
    other.chmod(0o700)
    monkeypatch.setattr(native, "_BINARY", binary)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(ValueError, match="executable"):
        native.binary_path()
    binary.symlink_to(other)
    with pytest.raises(ValueError, match="executable"):
        native.binary_path()
    binary.unlink()
    binary.write_text("fixture")
    with pytest.raises(ValueError, match="executable"):
        native.binary_path()
    binary.chmod(0o700)
    assert native.binary_path() == binary


@pytest.mark.parametrize(
    "changes",
    [
        {"frames": 0},
        {"start": -1},
        {"fps": 0},
        {"fps": 61},
        {"width": 95},
        {"height": 8},
        {"seed": True},
        {"seed": -1},
        {"seed": 2**32},
        {"frames": 3601},
        {"start": 999998},
        {"camera": "drift --out ."},
        {"wind": float("nan")},
        {"wind": 2.01},
        {"yaw": -20.01},
        {"pitch": float("inf")},
        {"pitch": 10.1},
        {"fov": 29.99},
        {"fov": 70.01},
        {"start": "0; exit"},
    ],
)
def test_invalid_native_arguments_rejected_before_launch(
    tmp_path: Path, changes: dict[str, Any]
) -> None:
    with pytest.raises(ValueError, match="Invalid native"):
        native.render(tmp_path / "shot.mov", **{**SHOT, **changes})


@pytest.mark.parametrize(
    "fault, message",
    [
        ("skip", "exactly"),
        ("extra", "exactly"),
        ("link", "linked"),
        ("shift", "Missing"),
        ("size", "Invalid 96x64"),
        ("truncated", "Invalid 96x64"),
        ("exit", "fixture failed"),
    ],
)
def test_invalid_frames_are_never_published(
    tmp_path: Path, fixture_binary: Path, monkeypatch: pytest.MonkeyPatch, fault: str, message: str
) -> None:
    monkeypatch.setenv("HAMR_FIXTURE_FAULT", fault)
    with pytest.raises(ValueError, match=message):
        native.render(tmp_path / "shot.mov", **SHOT)
    assert list(tmp_path.resolve().iterdir()) == [fixture_binary]


ffmpeg = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")), reason="requires FFmpeg"
)


@ffmpeg
def test_fixture_sequence_starts_at_requested_frame_and_encodes_exact_timing(
    tmp_path: Path, fixture_binary: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second = tmp_path / "take 1.mov", tmp_path / "take 2.mov"
    native.render(first, **SHOT)
    native.render(second, **SHOT)
    assert inspect_clip(first, **VIDEO)["unique_frames"] == VIDEO["frames"]
    assert first.read_bytes() == second.read_bytes()
    monkeypatch.setenv("HAMR_FIXTURE_CONTROLS", "1")
    native.render(tmp_path / "controls.mov", **SHOT, **CONTROLS)
    with pytest.raises(ValueError, match="already exists"):
        native.render(first, **SHOT)


@ffmpeg
def test_cli_uses_exact_shot_and_invalidates_a_changed_binary(
    tmp_path: Path,
    fixture_binary: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from hamr.movie.__main__ import main

    project = tmp_path / "movie.json"
    (tmp_path / "actor.yaml").write_text("name: Fixture\n")
    with wave.open(str(tmp_path / "master.wav"), "wb") as wav:
        wav.setparams((1, 2, 48000, 0, "NONE", ""))
        wav.writeframes(bytes(44 * 2000 * 2))
    monkeypatch.setenv("HAMR_FIXTURE_CONTROLS", "1")
    source = {"type": "native", "seed": SHOT["seed"], **CONTROLS}
    payload = {
        "version": 1,
        "title": "Native fixture",
        "producer": "test",
        "fps": 24,
        "width": 96,
        "height": 64,
        "rate": 48000,
        "master": "master.wav",
        "character": {"spec": "actor.yaml", "canon": "Off camera"},
        "budget": {"max_attempts_per_shot": 2, "max_total_frames": 50, "external_cents": 0},
        "shots": [
            {"id": "a", "start": 0, "end": 41, "direction": "Opening", "source": source},
            {"id": "b", "start": 41, "end": 44, "direction": "Cutaway", "source": source},
        ],
    }
    project.write_text(json.dumps(payload))
    monkeypatch.setattr(sys, "argv", ["hamr.movie", "render", str(project), "--shot", "b"])

    def run() -> dict[str, Any]:
        assert main() == 0
        result: dict[str, Any] = json.loads(capsys.readouterr().out)
        return result

    first = run()
    assert first["generated"] == ["b"]
    assert first["shots"][0]["status"] == "planned"
    assert first["shots"][1]["status"] == "pending"
    assert first["shots"][1]["native"]["start"] == 41
    assert first["shots"][1]["native"]["camera"] == "drift"
    assert run()["generated"] == []
    with fixture_binary.open("a") as stream:
        stream.write("# rebuilt fixture\n")
    updated = run()
    assert updated["generated"] == ["b"]
    assert updated["shots"][1]["candidate"] != first["shots"][1]["candidate"]
    assert updated["frames_charged"] == 6


@ffmpeg
@pytest.mark.skipif(os.getenv("RUN_NATIVE_SHOT") != "1", reason="requires local hamr-shot build")
def test_local_native_shot_is_repeatable_and_accepts_last_frame(tmp_path: Path) -> None:
    first, second = tmp_path / "one.mov", tmp_path / "two.mov"
    for shot in (first, second):
        native.render(shot, camera="drift", **SHOT)
        assert inspect_clip(shot, **VIDEO)["unique_frames"] == VIDEO["frames"]
    assert first.read_bytes() == second.read_bytes()

    end = tmp_path / "last.mov"
    boundary: _Video = dict(frames=1, width=16, height=16, fps=60)
    native.render(end, start=999999, seed=2**32 - 1, **boundary)
    assert inspect_clip(end, **boundary)["frames"] == 1
