"""Edit the JSON chunk of a binary glTF while keeping the mesh buffer intact."""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path

from hamr.core.constants import VRM_25_BONE_NAMES
from hamr.export.vrm_validator import parse_vrm_bytes


def linear_rgb(color: str) -> list[float]:
    """Convert a six-digit sRGB swatch to linear light, as used by glTF and Blender."""
    if not re.fullmatch(r"#?[0-9a-fA-F]{6}", color):
        raise ValueError(f"Expected a six-digit RGB color, got {color!r}")
    channels = (c / 255 for c in bytes.fromhex(color.lstrip("#")))
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
    # Match Blender's float32 material channels exactly.
    return list(struct.unpack("<3f", struct.pack("<3f", *linear)))


def _pack(model: dict, source: bytes) -> bytes:
    tail = memoryview(source)[20 + struct.unpack_from("<I", source, 12)[0] :]
    payload = json.dumps(model, separators=(",", ":"), allow_nan=False).encode()
    payload += b" " * (-len(payload) % 4)
    header = struct.pack(
        "<4sIII4s", b"glTF", 2, 20 + len(payload) + len(tail), len(payload), b"JSON"
    )
    return b"".join((header, payload, tail))


def humanoid_vrm(source: bytes, spec: dict) -> bytes:
    """Map only the known joints of Hamr's built-in T-pose rig."""
    model = parse_vrm_bytes(source)
    joints = {model["nodes"][i]["name"]: i for i in model["skins"][0]["joints"]}
    node = next(i for i, n in enumerate(model["nodes"]) if n.get("mesh") == 0)
    targets = model["meshes"][0]["extras"]["targetNames"]
    presets = {
        name: {"morphTargetBinds": [{"node": node, "index": i, "weight": 1.0}]}
        for i, name in enumerate(targets)
    }
    presets["blink"] = {
        "morphTargetBinds": [
            *presets["blinkLeft"]["morphTargetBinds"],
            *presets["blinkRight"]["morphTargetBinds"],
        ]
    }
    export = spec["export"]
    title = export["title"]
    model.setdefault("extensionsUsed", []).append("VRMC_vrm")
    model.setdefault("extensions", {})["VRMC_vrm"] = {
        "specVersion": "1.0",
        "expressions": {"preset": presets},
        "lookAt": {"type": "bone"},
        "meta": {
            "name": spec["name"] if title == "Hamr Character" else title,
            "authors": [export["author"]],
            "version": str(export["version"]),
            "licenseUrl": "https://vrm.dev/licenses/1.0/",
        },
        "humanoid": {"humanBones": {k: {"node": joints[k]} for k in VRM_25_BONE_NAMES}},
    }
    return _pack(model, source)


def variants(path: Path, material: str, colors: list[str], output: Path) -> list[Path]:
    """Write one new file per swatch. Validate the whole request before writing."""
    raw = path.read_bytes()
    model = parse_vrm_bytes(raw)
    if struct.unpack_from("<I", raw, 8)[0] != len(raw) or not isinstance(model, dict):
        raise ValueError("Invalid glTF container")
    materials = model.get("materials", [])
    matches = [m for m in materials if m.get("name") == material]
    if len(matches) != 1:
        names = ", ".join(m.get("name", "") for m in materials)
        raise ValueError(f"Expected one material named {material!r}. Available materials: {names}")
    pbr = matches[0].setdefault("pbrMetallicRoughness", {})
    alpha = pbr.get("baseColorFactor", [1, 1, 1, 1])[3]
    swatches = [linear_rgb(color) for color in colors]
    label = re.sub(r"[^\w-]", "_", material.lower())
    paths = [output / f"{path.stem}_{label}_{c.lstrip('#').lower()}{path.suffix}" for c in colors]
    if len(set(paths)) != len(paths):
        raise ValueError("Duplicate colors")
    for target in paths:
        if target.exists():
            raise FileExistsError(f"Already exists: {target}")
    output.mkdir(parents=True, exist_ok=True)
    for target, rgb in zip(paths, swatches, strict=True):
        pbr["baseColorFactor"] = [*rgb, alpha]
        with target.open("xb") as stream:
            stream.write(_pack(model, raw))
    return paths
