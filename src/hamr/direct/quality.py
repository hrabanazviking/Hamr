"""Diagnostics and pixel-for-pixel contact sheets for paired direct renders."""

from __future__ import annotations

from pathlib import Path
from statistics import fmean, median
from typing import Any

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont


def _frame(path: Path, size: tuple[int, int] | None = None) -> Image.Image:
    try:
        with Image.open(path) as image:
            if image.format not in {"PPM", "PNG"} or getattr(image, "n_frames", 1) != 1:
                raise ValueError(f"Expected a single PPM or PNG frame at {path}")
            if size is not None and image.size != size:
                raise ValueError(f"Frame size {image.size} differs from {size} at {path}")
            rgb: Image.Image = image.convert("RGB")
            return rgb
    except (OSError, EOFError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError(f"Unreadable frame at {path}") from exc


def inspect_frames(paths: list[Path], width: int, height: int) -> dict[str, Any]:
    """Measure displayed RGB changes and Rec. 709 luma on a 0–1 scale.

    Only unreadable, mismatched or effectively blank frames are rejected. The
    latter have at least 99.5% of pixels within four codes of black or white.
    Offsets identify the second frame of each pair, relative to paths[0].
    Repeats and large changes are review cues, including intentional holds
    and cuts. RGB differences can also reflect render noise or lighting.
    """
    if not paths or any(type(n) is not int or n <= 0 for n in (width, height)):
        raise ValueError("Expected frames with positive integer dimensions")
    previous = None
    levels: list[float] = []
    deltas: list[float] = []
    black = white = 0
    for path in paths:
        current = _frame(path, (width, height))
        y = np.asarray(current.convert("L", (0.2126, 0.7152, 0.0722, 0.0)))
        dark = int(np.count_nonzero(y <= 4))
        bright = int(np.count_nonzero(y >= 251))
        if max(dark, bright) >= 0.995 * y.size:
            tone = "black" if dark > bright else "white"
            raise ValueError(f"Near-{tone} frame at {path}")
        black += dark
        white += bright
        levels.append(float(y.mean()) / 255)
        if previous is not None:
            delta = ImageChops.difference(previous, current)
            deltas.append(float(np.asarray(delta).mean()) / 255)
        previous = current

    jumps = [abs(b - a) for a, b in zip(levels[:-1], levels[1:], strict=True)]
    typical = median(deltas) if deltas else 0.0
    # Flag exceptional changes without amplifying tiny quantization differences
    # or letting a short sequence of extreme jumps set its own high baseline.
    threshold = min(0.25, max(0.08, 4 * typical))
    frozen = [i for i, d in enumerate(deltas, 1) if d == 0]
    unstable = [
        i
        for i, (delta_rgb, jump) in enumerate(zip(deltas, jumps, strict=True), 1)
        if delta_rgb > threshold or jump > 0.20
    ]
    pixels = width * height * len(paths)
    return {
        "frames": len(paths),
        "mean_luma": fmean(levels),
        "min_luma": min(levels),
        "max_luma": max(levels),
        "near_black_fraction": black / pixels,
        "near_white_fraction": white / pixels,
        "mean_adjacent_delta": fmean(deltas) if deltas else 0.0,
        "median_adjacent_delta": typical,
        "max_adjacent_delta": max(deltas, default=0.0),
        "max_luma_jump": max(jumps, default=0.0),
        "frozen_frames": len(frozen),
        "frozen_offsets": frozen,
        "unstable_frames": len(unstable),
        "unstable_offsets": unstable,
    }


def _font(size: int, *, bold: bool = False) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    families = (
        ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "DejaVuSans-Bold.ttf")
        if bold
        else ("Menlo.ttc", "DejaVuSansMono.ttf")
    )
    for family in families:
        try:
            return ImageFont.truetype(family, size)
        except OSError:
            continue
    return ImageFont.load_default()


def comparison(metal: list[Path], cycles: list[Path], start: int, out: Path) -> None:
    """Write a new PNG of the first, middle and last pair at native resolution.

    For even lengths the later midpoint is shown. Short clips show each
    available pair once. Labels use absolute frame numbers starting at start.
    """
    if not metal or len(metal) != len(cycles) or type(start) is not int or start < 0:
        raise ValueError("Expected paired frames and a nonnegative integer start")
    selected = sorted({0, len(metal) // 2, len(metal) - 1})
    first = _frame(metal[0])
    w, h = first.size
    unit = min(32, max(14, w // 42))
    title = _font(unit + 3, bold=True)
    label = _font(unit)
    gap, caption = unit, 3 * unit
    cell = max(w, 20 * unit)
    stride = caption + h + gap
    sheet = Image.new("RGB", (2 * cell + 3 * gap, gap + len(selected) * stride), "#10161e")
    draw = ImageDraw.Draw(sheet)
    columns = (("Metal", "#72ddcd", metal), ("Blender Cycles", "#ffb370", cycles))
    for row, index in enumerate(selected):
        top = gap + row * stride
        stamp = f"FRAME {start + index:06d}"
        for col, (name, color, frames) in enumerate(columns):
            x = gap + col * (cell + gap)
            frame = first if row == col == 0 else _frame(frames[index], (w, h))
            draw.rectangle((x, top, x + cell - 1, top + 1), fill=color)
            draw.text((x, top + unit), name, font=title, fill=color)
            right = x + cell - draw.textlength(stamp, font=label)
            draw.text((right, top + unit + 2), stamp, font=label, fill="#e1e7ef")
            sheet.paste(frame, (x + (cell - w) // 2, top + caption))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("xb") as stream:
        sheet.save(stream, format="PNG")
