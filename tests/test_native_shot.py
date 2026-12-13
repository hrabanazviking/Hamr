"""Exercise the offline C++ shot renderer and Hamr's decoded movie contract."""

import shutil
import subprocess
from fractions import Fraction
from io import BytesIO
from pathlib import Path
from typing import TypedDict

import pytest
from PIL import Image, ImageChops

from hamr.movie import native
from hamr.movie.media import inspect_clip


class _Video(TypedDict):
    width: int
    height: int
    fps: int


VIDEO: _Video = {"width": 128, "height": 72, "fps": 24}


@pytest.fixture(scope="module")
def renderer(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build from this checkout, independent of any previously compiled executable."""
    if not shutil.which("c++"):
        pytest.skip("requires a C++17 compiler")
    source = Path(__file__).resolve().parents[1] / "native/hamr-shot/main.cpp"
    binary = tmp_path_factory.mktemp("native") / "hamr-shot"
    subprocess.run(
        ["c++", "-std=c++17", "-O2", "-ffp-contract=off", source, "-o", binary],
        check=True,
        timeout=60,
    )
    return binary


def test_physics(renderer: Path) -> None:
    """Exercise the slope, reflectance, root constraint and projection in isolation."""
    source = Path(__file__).resolve().parents[1] / "native/hamr-shot/test_physics.cpp"
    probe = renderer.with_name("test-physics")
    subprocess.run(["c++", "-std=c++17", source, "-o", probe], check=True, timeout=60)
    subprocess.run([probe], check=True, timeout=10)


def _render(
    renderer: Path, out: Path, start: int = 0, count: int = 5, **options: int | float | str
) -> list[bytes]:
    settings = {**VIDEO, "seed": 7, "camera": "locked", "wind": 1, **options}
    command = [str(renderer), "--out", str(out), "--start", str(start), "--count", str(count)]
    for key, value in settings.items():
        command.extend([f"--{key}", str(value)])
    subprocess.run(command, check=True, timeout=20)
    return [(out / f"frame-{i:06d}.ppm").read_bytes() for i in range(start, start + count)]


def test_absolute_time_and_restart(renderer: Path, tmp_path: Path) -> None:
    """Changing batch order, length or output path preserves every PPM byte."""
    complete = _render(renderer, tmp_path / "full", camera="drift")
    assert complete == _render(renderer, tmp_path / "second run", camera="drift")
    split = tmp_path / "split"
    tail = _render(renderer, split, start=2, count=3, camera="drift")
    head = _render(renderer, split, count=2, camera="drift")
    assert head + tail == complete
    assert [p.read_bytes() for p in sorted(split.glob("*.ppm"))] == complete
    # Frame 2 at 12 fps and frame 4 at 24 fps represent the same instant.
    assert _render(renderer, tmp_path / "half", 2, 1, fps=12, camera="drift") == complete[4:]


def _rgb(ppm: bytes) -> Image.Image:
    with Image.open(BytesIO(ppm)) as frame:
        assert frame.format == "PPM" and frame.size == (128, 72)
        rgb: Image.Image = frame.convert("RGB")
        return rgb


def test_visible_motion_and_controls(renderer: Path, tmp_path: Path) -> None:
    """Check decoded pixels so a changing header or a single pixel cannot fake motion."""
    frames = _render(renderer, tmp_path / "lake")
    images = [_rgb(ppm) for ppm in frames]
    assert len({img.tobytes() for img in images}) == len(frames)
    delta = ImageChops.difference(images[0], images[-1]).convert("L")
    assert sum(delta.histogram()[4:]) > delta.width * delta.height // 100
    # In this framing the sky stays put, the left plumes and open lake both move.
    assert delta.crop((0, 0, 128, 10)).getbbox() is None
    assert delta.crop((0, 22, 23, 31)).getbbox() is not None
    assert delta.crop((32, 41, 93, 70)).getbbox() is not None
    still = _render(renderer, tmp_path / "calm", wind=0)
    assert len({_rgb(ppm).tobytes() for ppm in still}) == 1
    assert _rgb(still[-1]).tobytes() != images[-1].tobytes()
    for key, value in (("seed", 8), ("wind", 2), ("yaw", -20), ("pitch", 10), ("fov", 70)):
        changed = _render(renderer, tmp_path / key, 4, 1, **{key: value})
        assert _rgb(changed[0]).tobytes() != images[-1].tobytes(), key
    for camera in ("push", "drift"):
        moving = _render(renderer, tmp_path / camera, 0, 2, wind=0, fps=1, camera=camera)
        assert _rgb(moving[0]).tobytes() != _rgb(moving[1]).tobytes()


def test_bounds_and_no_overwrite(renderer: Path, tmp_path: Path) -> None:
    """The last representable frame is valid, and a second run protects existing work."""
    out = tmp_path / "frames"
    (ppm,) = _render(renderer, out, 999999, 1, seed=2**32 - 1, fps=60, width=16, height=16)
    with Image.open(BytesIO(ppm)) as image:
        assert image.size == (16, 16)
        image.verify()
    with pytest.raises(subprocess.CalledProcessError):
        _render(renderer, out, 999999, 1, seed=0)
    assert (out / "frame-999999.ppm").read_bytes() == ppm
    with pytest.raises(subprocess.CalledProcessError):
        _render(renderer, out, 999998, 2)
    assert not (out / "frame-999998.ppm").exists()
    link = out / "frame-000002.ppm"
    link.symlink_to("absent.ppm")
    with pytest.raises(subprocess.CalledProcessError):
        _render(renderer, out)
    assert link.is_symlink() and not (out / "frame-000000.ppm").exists()
    with pytest.raises(subprocess.CalledProcessError):
        _render(renderer, out / "frame-999999.ppm")
    assert (out / "frame-999999.ppm").read_bytes() == ppm


@pytest.mark.parametrize(
    "args",
    [
        "--width 14",
        "--width 17",
        "--height 4098",
        "--height 24px",
        "--fps 0",
        "--fps 61",
        "--fps 24 --fps 24",
        "--fps 1.5",
        "--start -1",
        "--start 999999 --count 2",
        "--count 0",
        "--count 3601",
        "--seed -1",
        "--seed 4294967296",
        "--wind nan",
        "--wind inf",
        "--wind 2.01",
        "--yaw 21",
        "--pitch -11",
        "--fov 29",
        "--camera orbit",
        "--unknown 1",
        "--seed",
        "",
    ],
)
def test_bad_input(renderer: Path, tmp_path: Path, args: str) -> None:
    """A missing output path or malformed option fails before any frames are published."""
    options = ["--out", "frames", *args.split()] if args else ["--count", "1"]
    result = subprocess.run([renderer, *options], cwd=tmp_path, capture_output=True, timeout=10)
    assert result.returncode > 0
    assert not list(tmp_path.rglob("*.ppm"))


@pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")), reason="requires FFmpeg"
)
def test_movie_clock(renderer: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Decode a nonzero slice as a silent, zero-origin clip with exact sample times."""
    _render(renderer, tmp_path, start=37)
    clip = tmp_path / "slice.mp4"
    command = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-n", "-framerate", "24"]
    command += ["-start_number", "37", "-i", "frame-%06d.ppm", "-an", "-c:v", "libx264"]
    command += ["-pix_fmt", "yuv420p", "-qp", "0", "-g", "1", "-threads", "1", str(clip)]
    subprocess.run(command, cwd=tmp_path, check=True, timeout=30)
    report = inspect_clip(clip, frames=5, **VIDEO)
    assert report["unique_frames"] == 5
    # Use the real Hamr worker against this newly built binary. Only its fixed
    # checkout path changes for the test. Its validated MOV must decode identically.
    monkeypatch.setattr(native, "_BINARY", renderer.resolve())
    worker = tmp_path / "worker.mov"
    native.render(worker, start=37, frames=5, seed=7, **VIDEO)
    assert inspect_clip(worker, frames=5, **VIDEO) == report
    assert Fraction(report["video_time_base"]) * report["video_duration_ts"] == Fraction(5, 24)


def _reject_scenario(renderer: Path, folder: Path, *args: str) -> None:
    out = folder / "rejected"
    cmd = [str(renderer), "--out", str(out), "--count", "1", *args]
    result = subprocess.run(cmd, cwd=folder, capture_output=True, timeout=10)
    assert result.returncode > 0
    assert not list(out.glob("*.ppm"))


def test_scenario_defaults(renderer: Path, tmp_path: Path) -> None:
    """The original CLI selects lake-v1. Only lake-v2 opts into the new controls."""
    original = _render(renderer, tmp_path / "default", 5, 2)
    assert _render(renderer, tmp_path / "v1", 5, 2, scenario="lake-v1") == original
    v2 = _render(renderer, tmp_path / "v2", 5, 2, scenario="lake-v2")
    assert v2 != original
    assert v2 == _render(
        renderer,
        tmp_path / "explicit",
        5,
        2,
        scenario="lake-v2",
        **{
            "sun-altitude": 13,
            "sun-azimuth": 8,
            "sun-rate": -3,
            "wind-heading": 65,
            "wind-rate": 1,
            "epoch": 0,
            "sim-rate": 1,
            "sample-offset": 0,
        },
    )
    _reject_scenario(renderer, tmp_path, "--scenario", "lake-v3")
    _reject_scenario(renderer, tmp_path, "--epoch", "0")


@pytest.mark.parametrize(
    "name,low,high",
    [
        ("sun-altitude", -6, 78),
        ("sun-azimuth", -180, 180),
        ("sun-rate", -10, 10),
        ("wind-heading", -180, 180),
        ("wind-rate", 0, 4),
        ("epoch", 0, 86400),
        ("sim-rate", 0, 8),
        ("sample-offset", -0.5, 0.5),
    ],
)
def test_scenario_bounds(
    renderer: Path, tmp_path: Path, name: str, low: float, high: float
) -> None:
    """Even a neutral v2 option must not silently change an explicit v1 invocation."""
    flag = f"--{name}"
    _reject_scenario(renderer, tmp_path, flag, "0", "--scenario", "lake-v1")
    for bad in (low - 0.01, high + 0.01, "nan"):
        _reject_scenario(renderer, tmp_path, "--scenario", "lake-v2", flag, str(bad))
    default = _render(renderer, tmp_path / "default", 1, 1, scenario="lake-v2")
    _render(renderer, tmp_path / "low", 1, 1, scenario="lake-v2", **{name: low})
    assert _render(renderer, tmp_path / "high", 1, 1, scenario="lake-v2", **{name: high}) != default


def test_independent_sun_and_wind(renderer: Path, tmp_path: Path) -> None:
    """Isolate each cause of motion with a locked camera and a one-second interval."""

    def pair(label: str, sun: float, wind_rate: float, wind: float = 1) -> list[bytes]:
        frames = _render(
            renderer,
            tmp_path / label,
            0,
            2,
            fps=1,
            scenario="lake-v2",
            wind=wind,
            **{"sun-rate": sun, "wind-rate": wind_rate},
        )
        return [_rgb(ppm).tobytes() for ppm in frames]

    still = pair("paused", 0, 0)
    assert still[0] == still[1]
    calm = pair("calm", 0, 1, wind=0)
    assert calm[0] == calm[1] != still[0]
    sun = pair("sun", -3, 0)
    breeze = pair("breeze", 0, 1)
    both = pair("both", -3, 1)
    assert still[0] == sun[0] == breeze[0] == both[0]
    assert len({still[1], sun[1], breeze[1], both[1]}) == 4
    daylight = pair("calm-sun", -3, 1, wind=0)
    assert daylight[0] != daylight[1]


def test_scenario_clocks(renderer: Path, tmp_path: Path) -> None:
    """Check subframe continuity, absolute simulation time and an independent camera."""

    def sample(
        label: str, index: int, offset: float, rate: float, camera: str = "locked", count: int = 1
    ) -> list[bytes]:
        return _render(
            renderer,
            tmp_path / label,
            index,
            count,
            scenario="lake-v2",
            camera=camera,
            fps=6,
            epoch=0.5,
            **{"sample-offset": offset, "sim-rate": rate},
        )

    whole = sample("whole", 2, 0.5, 2, "drift", 5)
    assert sample("slice", 4, 0.5, 2, "drift", 2) == whole[2:4]
    assert sample("adjacent", 5, -0.5, 2, "drift") == whole[2:3]
    # (4 + 0.5) / 6 = 0.75 seconds on camera, 0.5 + 2 * 0.75 = 2 in the lake.
    assert sample("lake", 4, 0.5, 2) == _render(
        renderer, tmp_path / "t2", 48, 1, scenario="lake-v2"
    )
    frozen = sample("frozen", 4, 0, 0, count=2)
    assert frozen[0] == frozen[1]
    moving = sample("moving", 4, 0.5, 0, "drift", 2)
    assert moving[0] != moving[1]
    assert moving[:1] == _render(
        renderer,
        tmp_path / "camera",
        3,
        1,
        scenario="lake-v2",
        camera="drift",
        fps=4,
        epoch=0.5,
        **{"sim-rate": 0},
    )
