"""An editable example with one complete mesh and one complete collection."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .mixer import mix
from .timeline import Scene


def _keys() -> list[dict[str, Any]]:
    return [
        {"frame": origin + i, "offset": [0, 0, height]}
        for origin in (0, 56)
        for i, height in ((0, 0), (8, 1.1), (10, 1.1), (18, 0))
    ]


def write_config(folder: Path) -> Path:
    """Create a local tap recording and a self-contained score for the two props."""
    mix([dict(sample=0, gain_db=0, sound="tap")], folder / "tap.wav", start=0, end=9600, rate=48000)
    star = {
        "id": "star",
        "kind": "object",
        "name": "Amber",
        "start": 12,
        "keys": _keys(),
        "markers": [{"type": "contact", "name": "landing", "frame": i} for i in (18, 74)],
        "cues": [
            {
                "id": "rise",
                "when": {"type": "distance", "meters": 0.55, "every": 2.2},
                "sound": "bell",
                "gain_db": -5,
            },
            {
                "id": "land",
                "when": {"type": "contact", "name": "landing"},
                "sound": "tap.wav",
                "gain_db": -3,
            },
        ],
    }
    bell = {
        "id": "bell",
        "kind": "collection",
        "name": "Teal",
        "start": 40,
        "keys": _keys(),
        "markers": [{"type": "state", "name": "released", "frame": i} for i in (0, 56)],
        "cues": [
            {
                "id": "ring",
                "when": {"type": "state", "name": "released"},
                "sound": "bell",
                "gain_db": -2,
            },
            {
                "id": "rest",
                "when": {"type": "distance", "meters": 2.2, "every": 2.2},
                "sound": "tap.wav",
                "gain_db": -5,
            },
        ],
    }
    scene = Scene.model_validate(
        dict(
            version=1,
            blend="stage.blend",
            fps=24,
            rate=48000,
            width=640,
            height=360,
            frames=120,
            samples=6,
            entities=[star, bell],
        )
    )
    manifest = folder / "scene.json"
    with manifest.open("x", encoding="utf-8") as f:
        json.dump(scene.model_dump(exclude_none=True), f, indent=2)
        f.write("\n")
    return manifest
