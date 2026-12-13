"""High-resolution contact sheets, rendered entirely from numeric rails."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .curves import COLORS, library, strips


def draw(model, size=(320, 216), blink=0.0, transform=None):
    w, h = size
    factor = 3
    im = Image.new("RGB", (w * factor, h * factor), "#" + COLORS["base"])
    pen = ImageDraw.Draw(im)
    if transform is None:
        points = np.vstack([r for _, a, b in strips(model) for r in (a, b)])
        low, high = points.min(axis=0), points.max(axis=0)
        span = np.maximum(high - low, [1.43, 1.2])
        scale = 0.88 * min(w / span[0], h / span[1])
        offset = (np.array([w, h]) - (high + low) * scale) * 0.5
    else:
        scale, offset = transform
    for key, a, b in strips(model, blink):
        # Separate quads avoid self-intersecting outlines at the canthi.
        a, b = (np.rint((p * scale + offset) * factor).astype(int) for p in (a, b))
        for j in range(len(a) - 1):
            if np.array_equal(a[j], b[j]) and np.array_equal(a[j + 1], b[j + 1]):
                continue
            pen.polygon(
                [tuple(a[j]), tuple(b[j]), tuple(b[j + 1]), tuple(a[j + 1])], fill="#" + COLORS[key]
            )
    return im.resize(size, Image.Resampling.LANCZOS)


def atlas(out: Path, blink=0.0):
    models, index = library()
    w, h = 292, 249
    page = Image.new("RGB", (w * 5 + 16, h * ((len(models) + 4) // 5) + 98), "#18202d")
    pen = ImageDraw.Draw(page)
    try:
        f, title = [ImageFont.truetype("DejaVuSans.ttf", size) for size in (15, 24)]
    except OSError:
        try:
            f, title = [
                ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", size) for size in (15, 24)
            ]
        except OSError:
            f = title = ImageFont.load_default()
    pen.text(
        (20, 14),
        "ASTRALLY     /     EYE STUDIES   01                                    OPEN   "
        + str(round(100 * (1 - blink)))
        + "%",
        font=title,
        fill="#ffd69c",
    )
    pen.text(
        (20, 52),
        "Nose at left. L / R = subject side in source.  Ink and iris palette held fixed.   "
        "* = coarse or partially inferred.   Lower status refers to distinct strokes.",
        font=f,
        fill="#dfdfdf",
    )
    for i, (code, m) in enumerate(models.items()):
        r = index[code]
        x = 16 + i % 5 * w
        y = 88 + i // 5 * h
        page.paste(draw(m, (w - 12, h - 65), blink), (x, y))
        detail = f"{code}    {m['kind']}     /    {r['side'][0].upper()}" + (
            "   *" if r["confidence"] == "low" else ""
        )
        pen.text((x + 4, y + h - 59), detail, font=f, fill="#ffd69c")
        pen.text(
            (x + 4, y + h - 36),
            f"{r['subject']}     lower   {r['lower_state']}",
            font=f,
            fill="#cad7de",
        )
    with out.open("xb") as fp:
        page.save(fp, format="PNG")
