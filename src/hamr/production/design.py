"""Independent dimensioned drafting plate. No Blender or candidate imports."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from hamr.movie.project import sha256

N = 320
SCALE = 2.50
# Orthographic near/far inspection of the closed shell, lid and applied circular boss.
# The drawings constrain the named solids. Decorative relief is judged in the beauty views.
VIEWS = {
    "front": ([0, -5, 0.52], [0, 0, 0.52], "fit"),
    "right": ([5, 0, 0.52], [0, 0, 0.52], "holdout"),
    "rear": ([0, 5, 0.52], [0, 0, 0.52], "holdout"),
    "left": ([-5, 0, 0.52], [0, 0, 0.52], "holdout"),
    "top": ([0, 0, 5], [0, 0, 0], "holdout"),
    "bottom": ([0, 0, -5], [0, 0, 0], "holdout"),
}
# Camera basis is Blender local -Z, with Y up. Each tuple is eye, aim, lens, frame.
BEAUTY = {
    "closed": ([2.35, -5, 3.35], [0, 0, 0.48], 76, 1),
    "left": ([-3, -4, 2.1], [0, 0, 0.52], 70, 1),
    "rear": ([2.5, 4, 2.7], [0, 0, 0.55], 66, 1),
    "crown": ([0, -0.25, 5], [0, 0, 0.85], 58, 1),
    "travel": ([4.6, -3.6, 3.6], [0, 0.08, 1.06], 57, 30),
    "open": ([1.85, -5, 3.55], [0, 0.05, 1.13], 50, 60),
}
HERO = ([2.55, -5.6, 3.75], [0, 0.05, 1.11], 53)
# Each floor is a veto. A low-weight feature cannot be bought off by better bulk fit.
LIMITS = {
    "outer_iou": 0.965,
    "edge_px": 1.8,
    "lid_iou": 0.925,
    "boss_iou": 0.875,
    "boss_center_px": 1.25,
    "radius_error": 0.006,
    "joint_drift": 0.0001,
    "clearance": -0.005,
    "peak_step_deg": 4.6,
    "travel_error_deg": 0.05,
    "clipped_fraction": 0.03,
    "max_rounds": 5,
    "max_decode_mae": 6.5,
    "min_motion_mae": 10.0,
    "max_jump_mae": 35.0,
    "max_hold_mae": 2.0,
    "min_unique_frames": 38,
}
DIMENSIONS = {"body_radius": 1.0, "lid_radius": 1.0, "clasp_radius": 0.135}
INITIAL = {"body_radius": 1.0, "lid_radius": 0.90, "clasp_radius": 0.084, "finish": "draft"}


def plate(name: str) -> np.ndarray:
    """Project the analytic drawing directly at pixel centers in an orthographic view."""
    row, col = np.indices((N, N))
    x = (col + 0.5 - N / 2) * SCALE / N
    y = (N / 2 - row - 0.5) * SCALE / N
    result = np.zeros((N, N), dtype=np.uint8)
    if name in ("top", "bottom"):
        result[x * x + y * y <= 1.0] = 2 if name == "top" else 1
    else:
        z = y + 0.52
        result[(abs(x) <= 1) & (z >= 0) & (z < 0.8)] = 1
        result[(abs(x) <= 1) & (z >= 0.8) & (z <= 1.04)] = 2
        if name == "front":
            result[(x * x + (z - 0.635) ** 2) <= 0.135**2] = 3
        if name in ("right", "left"):
            side = x if name == "left" else -x
            result[(side >= 1) & (side <= 1.04) & (abs(z - 0.635) <= 0.135)] = 3
    return result


def draw(folder: Path) -> dict[str, Any]:
    """Author original design constraints before any Blender invocation."""
    refs = {}
    for name, (eye, aim, role) in VIEWS.items():
        dest = folder / f"{name}.png"
        with dest.open("xb") as f:
            Image.fromarray(plate(name)).save(f, format="PNG")
        refs[name] = dict(eye=eye, aim=aim, role=role, scale=SCALE, sha256=sha256(dest))
    return contract(refs)


def contract(refs: dict[str, Any]) -> dict[str, Any]:
    """Build the static authoring contract separately from the input image bytes."""
    return {
        "schema": "astrally.casket.v1",
        "producer": "Astra",
        "title": "Nocturne",
        "origin": "Original orthographic construction from dimensions. No rendered source.",
        "unit": "1 Blender unit = 0.10 metre",
        "dimensions": DIMENSIONS,
        "observations": [
            "Closed case diameter 200 mm. Gold rims align with the body all around.",
            "Seam 80 mm above the table, lid 24 mm high, front boss diameter 27 mm at z=63.5 mm.",
            "Deep teal lacquer, warm gold relief, textile lining and pale pearls "
            "need distinct highlights.",
            "Hinge axis runs along X at rear tangent. Front lifts to 96 degrees without sinking.",
        ],
        "scope": {
            "required": ["technical", "likeness", "art", "motion"],
            "na": {
                "character": "Standalone still life without a performer",
                "audio": "Silent articulated product study",
            },
        },
        "views": refs,
        "resolution": N,
        "beauty": BEAUTY,
        "hero": HERO,
        "limits": LIMITS,
        "timing": {"first": 1, "last": 60, "fps": 24, "degrees": 96.0},
        "weights": {"outer": 0.72, "lid": 0.20, "boss": 0.08},
        "initial": INITIAL,
        "render": {
            "view": 416,
            "view_spp": 6,
            "still": 1080,
            "still_spp": 32,
            "movie": 576,
            "movie_spp": 5,
            "device": "CPU",
            "transform": "AgX",
            "seed": 17,
        },
    }
