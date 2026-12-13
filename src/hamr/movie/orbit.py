"""Read a Hamr portrait_orbit.py camera report without running Blender or approving art."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from .project import read_json, sha256


def _inside(root: Path, name: Path) -> Path:
    path = (root / name).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"Expected a local project file: {name}")
    return path


def orbit(root: Path, report: Path, scene: Path) -> dict[str, Any]:
    root = root.resolve(strict=True)
    report = _inside(root, report)
    scene = _inside(root, scene)
    data = read_json(report)
    scene_sha = sha256(scene)
    if data["source_sha256"] != scene_sha:
        raise ValueError("Camera report belongs to a different saved scene")
    with scene.open("rb") as stream:
        if stream.read(7) != b"BLENDER":
            raise ValueError("Expected an uncompressed Blender scene")
    views = data["views"]
    if not isinstance(views, dict) or not all(isinstance(v, dict) for v in views.values()):
        raise ValueError("Invalid camera report views")
    names: dict[str, int | None] = {f"az{angle:03}": angle for angle in range(0, 360, 45)}
    names["overhead"] = None
    missing = names.keys() - views.keys()
    if missing:
        raise ValueError(f"Missing orbit views: {sorted(missing)}")
    first = views["az000"]
    center = np.asarray(first["aim"], dtype=float)
    position = np.asarray(first["position"], dtype=float)
    if center.shape != (3,) or position.shape != (3,):
        raise ValueError("Invalid orbit pivot")
    radius = float(np.linalg.norm(position - center))
    scale = float(first["scale"])
    if not (0 < radius < math.inf and 0 < scale < math.inf):
        raise ValueError("Invalid orbit distance or scale")

    def unreviewed(path: Path) -> dict[str, str]:
        return {"path": str(path.relative_to(root)), "sha256": sha256(path), "approved_by": ""}

    rows = []
    pixels = set()
    for name, angle in names.items():
        camera = views[name]
        if camera["angle"] != angle or camera["scale"] != scale or camera["aim"] != first["aim"]:
            raise ValueError(f"{name}: mismatched angle, framing or target")
        if camera.get("projection", "ORTHO") not in ("ORTHO", "orthographic"):
            raise ValueError(f"{name}: expected orthographic camera")
        # Hamr front is -Y. Blender cameras look down local -Z.
        t = math.radians(angle or 0)
        back = (
            np.array([-math.sin(t), -math.cos(t), 0]) if angle is not None else np.array([0, 0, 1])
        )
        up = np.array([0, 0, 1] if angle is not None else [0, 1, 0])
        expected = np.eye(4)
        expected[:3, :3] = np.column_stack((np.cross(up, back), up, back))
        expected[:3, 3] = center + radius * back
        for raw, target in (
            (camera["position"], expected[:3, 3]),
            (camera["camera_matrix"], expected),
        ):
            actual = np.asarray(raw, dtype=float)
            if actual.shape != target.shape or not np.allclose(actual, target, rtol=0, atol=1e-5):
                raise ValueError(f"{name}: incorrect orbit camera transform")
        path = _inside(root, report.with_name(name + ".png"))
        with Image.open(path) as image:
            if image.format != "PNG" or image.size != (data["size"], data["size"]):
                raise ValueError(f"{name}: unexpected image size or format")
            pixels.add(hashlib.sha256(image.convert("RGBA").tobytes()).digest())
        rows.append(
            {
                "scene_sha256": scene_sha,
                "image": unreviewed(path),
                "azimuth_degrees": angle or 0,
                "elevation_degrees": 90 if angle is None else 0,
                "projection": "orthographic",
                "ortho_scale": scale,
                "distance": radius,
                "target": first["aim"],
            }
        )
    if len(pixels) != 9:
        raise ValueError("Repeated image pixels in nine-view evidence")
    return {"camera_report": unreviewed(report), "rebuilt": unreviewed(scene), "nine_view": rows}
