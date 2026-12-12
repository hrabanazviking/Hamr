"""
Builder — The forge pipeline. Spec → Resolve → Character → VRM.

The builder orchestrates every forge in sequence:
1. Parse & validate spec
2. Resolve through forges (hair, face, clothing)
3. Set up Blender scene
4. Import base mesh
5. Apply body proportions
6. Apply textures & colors
7. Apply hair, face, clothing
8. Set up VRM metadata & bone mapping
9. Export VRM

It never opens a GUI. It speaks to Blender through
the command line, like a völva speaking to the beyond.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from hamr.core.errors import BuildError, HamrError, SpecValidationError
from hamr.core.models import CharacterSpec
from hamr.core.spec import Spec
from hamr.core.validate import validate_spec

logger = logging.getLogger("hamr.builder")


def _resolve_forges(char: CharacterSpec) -> dict[str, Any]:
    """
    Run all three forges and produce a resolved build config.

    The forges transform declarative specs into concrete parameters
    that the Blender build script can apply directly.

    Returns:
        Dict with keys 'hair', 'face', 'clothing', each containing
        the forge's resolved build result as a plain dict.
    """
    from hamr.clothing import resolve_clothing
    from hamr.face import resolve_face
    from hamr.hair import resolve_hair

    config: dict[str, Any] = {}

    # Hair Forge
    try:
        hair_result = resolve_hair(char.hair)
        config["hair"] = hair_result.to_dict()
        logger.info(f"💇 Hair resolved: style={char.hair.style}, length={char.hair.length}")
    except Exception as e:
        logger.warning(f"Hair forge failed, using defaults: {e}")
        config["hair"] = None

    # Face Forge
    try:
        face_result = resolve_face(char.face)
        config["face"] = face_result.to_dict()
        logger.info(f"👁 Face resolved: jaw={char.face.jaw}, eyes={char.face.eyes.shape}")
    except Exception as e:
        logger.warning(f"Face forge failed, using defaults: {e}")
        config["face"] = None

    # Clothing Forge — resolve each clothing layer
    try:
        clothing_results = []
        for clothing_spec in char.clothing:
            clothing_result = resolve_clothing(clothing_spec)
            clothing_results.append(clothing_result.to_dict())
        config["clothing"] = clothing_results
        logger.info(f"👕 Clothing resolved: {len(clothing_results)} layers")
    except Exception as e:
        logger.warning(f"Clothing forge failed: {e}")
        config["clothing"] = []

    return config


def build(
    spec_path: str | Path,
    output_dir: str | Path,
    format: str = "vrm",
    base_mesh: str | Path | None = None,
    validate: bool = True,
) -> Path:
    """
    Build a character from a spec file.

    This is the primary entry point. Give it a YAML spec and
    an output directory, and it forges a character.

    Args:
        spec_path: Path to the YAML spec file.
        output_dir: Directory for output files.
        format: Export format ("vrm" or "glb").
        base_mesh: Override base mesh path.
        validate: Run validation before building.

    Returns:
        Path to the exported file.

    Raises:
        SpecValidationError: If the spec fails validation.
        BuildError: If the build pipeline fails.
        ExportError: If the export fails.
    """
    from hamr.core.pipeline import BuildPipeline

    result = BuildPipeline().build(spec_path, output_dir, format, base_mesh, validate)
    if not result.success or result.output_path is None:
        message = "; ".join(result.errors)
        if message.startswith("Spec parse error"):
            raise SpecValidationError(message)
        raise BuildError(message)
    return result.output_path


def validate_only(spec_path: str | Path) -> list[str]:
    """
    Validate a spec without building.

    Returns a list of error messages (empty if valid).
    """
    spec = Spec.from_yaml(spec_path)
    return validate_spec(spec.character)


def inspect(path: str | Path, targets: list[str] | None = None) -> dict[str, Any]:
    """
    Inspect a VRM/GLB file for compliance.

    Args:
        path: Path to the VRM/GLB file.
        targets: Compliance targets (e.g., ["VRCHAT"]).

    Returns:
        Dict with compliance info.
    """
    path = Path(path)
    if not path.exists():
        raise HamrError(f"File not found: {path}")

    # Basic file info
    result: dict[str, Any] = {
        "path": str(path),
        "size_mb": path.stat().st_size / (1024 * 1024),
        "exists": True,
        "targets": targets or [],
        "checks": [],
    }

    from hamr.export.vrm_validator import parse_vrm_bytes

    try:
        model = parse_vrm_bytes(path.read_bytes())
        result["materials"] = [m.get("name") for m in model.get("materials", [])]
        result["meshes"] = len(model.get("meshes", []))
        result["joints"] = sum(len(s["joints"]) for s in model.get("skins", []))
        result["extensions"] = model.get("extensionsUsed", [])
    except (ValueError, OSError, TypeError, AttributeError, KeyError) as exc:
        raise HamrError(f"Cannot inspect {path}: {exc}") from exc
    logger.info(f"Inspection for {path}: {result['size_mb']:.1f} MB")
    return result