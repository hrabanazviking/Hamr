"""Local adapter for the repository's C++ shot renderer. No manifest commands."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from .media import inspect_clip

_BINARY = Path(__file__).resolve().parents[3] / "native/hamr-shot/build/hamr-shot"
_SEQUENCE = "frame-%06d.ppm"


def binary_path() -> Path:
    """Accept only the checkout build, including when PATH names another renderer."""
    path = _BINARY
    if not path.is_file() or path.resolve() != path or not os.access(path, os.X_OK):
        raise ValueError(f"Expected a local executable without symlinks at {path}")
    return path


def _run(argv: list[str], work: Path) -> None:
    try:
        subprocess.run(
            argv,
            cwd=work,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            timeout=600,
            check=True,
        )
    except subprocess.CalledProcessError as exc:
        raise ValueError(f"{argv[0]} failed ({exc.returncode}): {exc.stderr[-1200:]}") from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"Cannot run {argv[0]}: {exc}") from exc


def _check_frames(folder: Path, start: int, count: int, width: int, height: int) -> None:
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Missing native frame directory")
    if sum(1 for _ in folder.iterdir()) != count:
        raise ValueError(f"Expected exactly {count} native frames")
    # Require one complete 8-bit RGB raster per file before FFmpeg sees the sequence.
    header = f"P6\n{width} {height}\n255\n".encode("ascii")
    size = len(header) + 3 * width * height
    for number in range(start, start + count):
        frame = folder / (_SEQUENCE % number)
        if frame.is_symlink() or not frame.is_file():
            raise ValueError(f"Missing or linked native frame {frame.name}")
        with frame.open("rb") as stream:
            if frame.stat().st_size != size or stream.read(len(header)) != header:
                raise ValueError(f"Invalid {width}x{height} native frame {frame.name}")


def render(
    destination: Path,
    *,
    start: int,
    frames: int,
    fps: int,
    width: int,
    height: int,
    seed: int,
    camera: str = "locked",
    wind: float = 1.0,
    yaw: float = 0.0,
    pitch: float = -2.0,
    fov: float = 38.0,
) -> None:
    """Render the zero-based half-open range [start, start + frames) to a silent MOV."""
    if (
        any(type(n) is not int for n in (start, frames, fps, width, height, seed))
        or start < 0
        or not 1 <= frames <= 3600
        or start + frames > 1_000_000
        or not 1 <= fps <= 60
        or any(not 16 <= n <= 4096 or n % 2 for n in (width, height))
        or not 0 <= seed < 2**32
    ):
        raise ValueError("Invalid native frame range, rate, dimensions or seed")
    controls = {
        "wind": (wind, 0, 2),
        "yaw": (yaw, -20, 20),
        "pitch": (pitch, -10, 10),
        "fov": (fov, 30, 70),
    }
    if camera not in ("locked", "drift", "push"):
        raise ValueError("Invalid native camera")
    for name, (value, low, high) in controls.items():
        if type(value) not in (int, float) or not low <= value <= high:
            raise ValueError(f"Invalid native {name}")
    binary = binary_path()
    if destination.exists() or destination.is_symlink():
        raise ValueError(f"Destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temp:
        work = Path(temp).resolve()
        folder = work / "frames"
        cmd = [str(binary), "--out", str(folder), "--start", str(start), "--count", str(frames)]
        cmd += ["--fps", str(fps), "--width", str(width), "--height", str(height)]
        cmd += ["--seed", str(seed), "--camera", camera]
        for name, (value, _, _) in controls.items():
            cmd += [f"--{name}", str(value)]
        _run(cmd, work)
        _check_frames(folder, start, frames, width, height)
        encode = ["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-n"]
        encode += ["-protocol_whitelist", "file", "-f", "image2", "-framerate", str(fps)]
        encode += ["-start_number", str(start), "-start_number_range", "1", "-i", _SEQUENCE]
        encode += ["-an", "-c:v", "libx264", "-qp", "0", "-g", "1", "-threads:v", "1"]
        encode += [
            "-pix_fmt",
            "yuv420p",
            "-fps_mode",
            "passthrough",
            "-enc_time_base:v",
            f"1:{fps}",
        ]
        clip = work / "shot.mov"
        _run([*encode, "-f", "mov", str(clip)], folder)
        inspect_clip(clip, frames=frames, fps=fps, width=width, height=height)
        os.link(clip, destination)
