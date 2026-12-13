"""Prepare registered stills for an independent pairwise visual assessment."""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from hamr.movie.project import sha256

from .inspect import sheet
from .records import history, save


def compare_takes(
    root: Path, first: str, second: str, dest: Path, *, blind: bool
) -> dict[str, Any]:
    """Shuffle whole versions, never individual angles. Keep the receipt with the producer."""
    brief, entries = history(root)
    versions = {e["id"]: e for e in entries}
    if first == second or not {first, second} <= set(versions):
        raise ValueError("Select two distinct, sealed iterations")
    location = dest.resolve()
    protected = [
        root / "plates",
        *(root / v for v in versions),
        *(root / (v + "-film") for v in versions),
    ]
    if any(location.is_relative_to(path.resolve()) for path in protected):
        raise ValueError("Comparison output must stay outside sealed inputs and takes")
    order = [first, second]
    if blind and secrets.randbits(1):
        order.reverse()
    ids = ["A", "B"] if blind else order
    dest.mkdir(parents=True, exist_ok=False)
    pages = []
    for index, angles in enumerate((("closed", "crown", "open"), ("left", "rear", "travel")), 1):
        items = []
        for label, version in zip(ids, order, strict=True):
            for angle in angles:
                frame = brief["beauty"][angle][3]
                items.append(
                    (
                        f"{label}   /   {angle.upper()}   /   F{frame:02d}",
                        root / version / f"{angle}.png",
                    )
                )
        page = dest / f"pair-{index}.png"
        sheet(items, page)
        pages.append(page)
    key = {
        label: {"iteration": version, "pin": versions[version]["pin"]}
        for label, version in zip(ids, order, strict=True)
    }
    save(
        dest / "producer-key.json",
        {
            "mapping": key,
            "brief": sha256(root / "brief.json"),
            "pages": {p.name: sha256(p) for p in pages},
            "still_evidence_only": True,
        },
    )
    return {"show": [str(p) for p in pages], "blind": blind, "review": "pending"}
