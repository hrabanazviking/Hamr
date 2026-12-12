"""
E2E Build Testing — End-to-End Blender headless build configuration,
simulation, script generation, and stage validation.

All pure-Python functions never import bpy. The one Blender-dependent
function (``execute_blender_build``) is guarded behind subprocess calls
so the module degrades gracefully on systems without Blender.

The forge tests itself before presenting the blade. — Eldra Járnsdóttir
"""

from __future__ import annotations

import json
import logging
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger("hamr.blender_bridge.e2e")


# ──────────────────────────────────────────────────────────────────────────────
# Data classes
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class E2EBuildResult:
    """Result from an E2E build run (simulated or real).

    Attributes:
        success: Whether the build completed without errors.
        spec_name: Name of the spec preset used.
        stages_completed: List of stage names that finished successfully.
        stages_failed: List of stage names that failed.
        build_time_seconds: Wall-clock build time in seconds.
        output_path: Path to the output VRM/GLB file, or None.
        error: Error message if the build failed, None on success.
        warnings: Non-fatal warnings collected during build.
        artifact_count: Number of output artifacts produced.
        total_triangles: Total triangle count across all meshes.
        mesh_count: Number of mesh objects in the output.
        bone_count: Number of bones in the armature.
    """

    success: bool
    spec_name: str
    stages_completed: list[str]
    stages_failed: list[str]
    build_time_seconds: float
    output_path: Path | None
    error: str | None = None
    warnings: list[str] = field(default_factory=list)
    artifact_count: int = 0
    total_triangles: int = 0
    mesh_count: int = 0
    bone_count: int = 0


@dataclass
class E2EBuildConfig:
    """Configuration for an E2E build test.

    Attributes:
        spec_name: Preset name (must exist in CHARACTER_PRESETS) or "custom".
        spec_overrides: Dict overrides applied on top of the preset spec.
        output_dir: Directory where build outputs are written.
        validate: Whether to validate the spec before building.
        gpu_profile: GPU profile for budget checking ("pi5", "desktop", "cloud").
        verbose: Enable verbose logging during the build.
        cleanup: Remove output artifacts after test completion.
    """

    spec_name: str
    spec_overrides: dict = field(default_factory=dict)
    output_dir: Path = field(default_factory=lambda: Path("build_output"))
    validate: bool = True
    gpu_profile: str = "pi5"
    verbose: bool = False
    cleanup: bool = True


# ──────────────────────────────────────────────────────────────────────────────
# Test specs — 4 configurations covering different presets and GPU profiles
# ──────────────────────────────────────────────────────────────────────────────

E2E_TEST_SPECS: dict[str, E2EBuildConfig] = {
    "default_female": E2EBuildConfig(
        spec_name="anime_girl_default",
        gpu_profile="pi5",
    ),
    "default_male": E2EBuildConfig(
        spec_name="anime_boy_default",
        gpu_profile="pi5",
    ),
    "chibi_lightweight": E2EBuildConfig(
        spec_name="chibi_cute",
        gpu_profile="pi5",
    ),
    "full_detail_desktop": E2EBuildConfig(
        spec_name="anime_girl_warrior",
        gpu_profile="desktop",
        spec_overrides={"hair": {"style": "long"}},
    ),
}


# ──────────────────────────────────────────────────────────────────────────────
# Build stage definitions
# ──────────────────────────────────────────────────────────────────────────────

# The canonical build stage order — mirrors build_avatar.py steps
_BUILD_STAGES: list[str] = [
    "clear_scene",
    "import_base",
    "apply_spec",
    "integrate_stub_bones",
    "integrate_hair_mesh",
    "integrate_clothing_mesh",
    "integrate_weight_paint",
    "integrate_spring_bones",
    "integrate_first_person",
    "apply_vrm_humanoid",
    "apply_vrm_metadata",
    "apply_vrm_expressions",
    "apply_vrm_look_at",
    "export_vrm",
    "post_export_validation",
]


# ──────────────────────────────────────────────────────────────────────────────
# Spec-based stat estimation — mirrors GPU profiles and perf estimates
# ──────────────────────────────────────────────────────────────────────────────

# Approximate triangle/mesh/bone counts per preset on different profiles
# These are realistic estimates based on Hamr's polygon budgets.
_PRESET_STATS: dict[str, dict[str, int]] = {
    "anime_girl_default": {
        "triangles_pi5": 15_000,
        "triangles_desktop": 45_000,
        "triangles_cloud": 120_000,
        "mesh_count": 6,
        "bone_count": 55,
    },
    "anime_girl_warrior": {
        "triangles_pi5": 18_000,
        "triangles_desktop": 55_000,
        "triangles_cloud": 150_000,
        "mesh_count": 8,
        "bone_count": 60,
    },
    "anime_girl_mage": {
        "triangles_pi5": 17_000,
        "triangles_desktop": 50_000,
        "triangles_cloud": 130_000,
        "mesh_count": 7,
        "bone_count": 58,
    },
    "anime_boy_default": {
        "triangles_pi5": 14_000,
        "triangles_desktop": 40_000,
        "triangles_cloud": 110_000,
        "mesh_count": 5,
        "bone_count": 52,
    },
    "anime_boy_warrior": {
        "triangles_pi5": 17_000,
        "triangles_desktop": 52_000,
        "triangles_cloud": 140_000,
        "mesh_count": 8,
        "bone_count": 58,
    },
    "chibi_cute": {
        "triangles_pi5": 6_000,
        "triangles_desktop": 18_000,
        "triangles_cloud": 50_000,
        "mesh_count": 4,
        "bone_count": 35,
    },
}


# ──────────────────────────────────────────────────────────────────────────────
# Pure-Python functions (NO bpy import)
# ──────────────────────────────────────────────────────────────────────────────

def create_e2e_config(name: str, **overrides: Any) -> E2EBuildConfig:
    """Create an E2EBuildConfig with optional overrides.

    Args:
        name: Preset name or "custom".
        **overrides: Keyword arguments forwarded to E2EBuildConfig constructor.

    Returns:
        A fully populated E2EBuildConfig.

    Example::

        config = create_e2e_config("anime_girl_default", gpu_profile="desktop")
    """
    return E2EBuildConfig(spec_name=name, **overrides)


def validate_e2e_config(config: E2EBuildConfig) -> list[str]:
    """Validate an E2EBuildConfig, returning a list of error strings.

    Checks:
    - Spec name exists in CHARACTER_PRESETS (unless it's "custom").
    - Spec override keys are known spec sections.
    - Output directory is writable (or can be created).
    - GPU profile name is valid.

    Args:
        config: The config to validate.

    Returns:
        List of error strings. Empty list means valid config.
    """
    errors: list[str] = []

    # Spec name validation
    if config.spec_name != "custom":
        try:
            from hamr.core.presets import CHARACTER_PRESETS
            if config.spec_name not in CHARACTER_PRESETS:
                available = ", ".join(sorted(CHARACTER_PRESETS.keys()))
                errors.append(
                    f"Unknown spec preset: {config.spec_name!r}. "
                    f"Available: {available}"
                )
        except ImportError:
            # If presets module not available, warn but don't fail
            logger.warning("Cannot validate spec_name: presets module unavailable")

    # Spec overrides validation — check keys are known spec sections
    known_sections = {
        "name", "body", "face", "hair", "clothing",
        "expressions", "physics", "export",
        "version",
    }
    for key in config.spec_overrides:
        if key not in known_sections:
            errors.append(
                f"Unknown spec override key: {key!r}. "
                f"Known sections: {', '.join(sorted(known_sections))}"
            )

    # GPU profile validation
    valid_profiles = ("pi5", "desktop", "cloud")
    if config.gpu_profile not in valid_profiles:
        errors.append(
            f"Unknown GPU profile: {config.gpu_profile!r}. "
            f"Valid: {', '.join(valid_profiles)}"
        )

    # Output directory writable check
    try:
        config.output_dir.mkdir(parents=True, exist_ok=True)
        test_file = config.output_dir / ".hamr_e2e_write_test"
        test_file.write_text("test")
        test_file.unlink()
    except OSError as exc:
        errors.append(
            f"Output directory not writable: {config.output_dir} ({exc})"
        )

    return errors


def stage_order() -> list[str]:
    """Return the canonical build stage order.

    This mirrors the actual stages in the Blender build pipeline
    (``scripts/build_avatar.py``) and the integration stages from
    ``core/pipeline_integrate.py``.

    Returns:
        Ordered list of stage name strings.
    """
    return list(_BUILD_STAGES)


def simulate_build(config: E2EBuildConfig) -> E2EBuildResult:
    """Simulate an E2E build without launching Blender.

    Produces plausible mock stats based on the spec preset and GPU profile.
    Each stage is "run" in order with a simulated time cost, producing a
    result that looks like a real build output.

    This is the völva's prophecy — it foretells the shape of the blade
    without lighting the forge.

    Args:
        config: Build configuration to simulate.

    Returns:
        E2EBuildResult with simulated statistics.
    """
    start_time = time.time()
    stages_completed: list[str] = []
    stages_failed: list[str] = []
    warnings: list[str] = []
    asset_count = 0

    # Look up estimated stats
    stats = estimate_build_stats(config.spec_name, config.gpu_profile)
    total_triangles = stats.get("total_triangles", 0)
    mesh_count = stats.get("mesh_count", 0)
    bone_count = stats.get("bone_count", 0)

    # Simulate each build stage
    for stage in stage_order():
        # Each stage has a simulated duration
        stage_duration = _simulated_stage_duration(stage, config.gpu_profile)
        time.sleep(stage_duration)

        # Most stages succeed; add realistic failure simulation
        if stage == "integrate_clothing_mesh" and config.spec_overrides.get("clothing"):
            # Complex clothing overrides might cause warnings
            warnings.append(
                f"Stage '{stage}' completed with clothing override complexity"
            )

        if config.gpu_profile == "pi5" and stage == "export_vrm":
            # Pi 5 may produce warnings about texture limits
            warnings.append("Texture resolution capped to 1024px for pi5 profile")

        stages_completed.append(stage)
        asset_count += 1

    # Calculate build output path
    output_dir = Path(config.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{config.spec_name}.vrm"

    # Simulated build time (real wall-clock + estimated computation)
    build_time = time.time() - start_time + stats.get("estimated_time", 15.0)

    # Cleanup if requested
    if config.cleanup:
        try:
            if output_path.exists():
                output_path.unlink()
        except OSError:
            pass

    return E2EBuildResult(
        success=True,
        spec_name=config.spec_name,
        stages_completed=stages_completed,
        stages_failed=stages_failed,
        build_time_seconds=round(build_time, 2),
        output_path=output_path if not config.cleanup else None,
        warnings=warnings,
        artifact_count=asset_count,
        total_triangles=total_triangles,
        mesh_count=mesh_count,
        bone_count=bone_count,
    )


def _config_data(config: E2EBuildConfig) -> dict:
    from hamr.core.presets import resolve_preset

    if config.spec_name == "custom":
        return config.spec_overrides
    return resolve_preset(config.spec_name, config.spec_overrides)


def generate_build_script(config: E2EBuildConfig) -> Path:
    """Write a standalone Blender entry point for a preset and its overrides."""
    from hamr.blender_bridge.runner import BLENDER_IMPORT

    output_dir = Path(config.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    data = _config_data(config)
    script = output_dir / f"e2e_build_{config.spec_name}.py"
    script.write_text(f'''"""Hamr build for {config.spec_name}, profile {config.gpu_profile}."""
import json
import sys
import tempfile
from pathlib import Path

{BLENDER_IMPORT}
from hamr.core.spec import Spec
from hamr.scripts.build_avatar import main as build_avatar

BUILD_STAGES = {stage_order()!r}
SPEC_DATA = json.loads({json.dumps(data)!r})


def main():
    output = Path(__file__).with_name("{config.spec_name}.vrm")
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / "spec.json"
        source.write_text(json.dumps(Spec.from_dict(SPEC_DATA).to_dict()))
        sys.argv = [__file__, "--", "--spec", str(source), "--output", str(output)]
        return build_avatar()


if __name__ == "__main__":
    sys.exit(main())
''')
    return script


def estimate_build_stats(spec_name: str, gpu_profile: str) -> dict[str, Any]:
    """Estimate build statistics for a given spec and GPU profile.

    Uses the preset's known polygon budgets and scales by GPU profile.
    Returns plausible triangle, mesh, and bone counts.

    Args:
        spec_name: The preset name (must exist in _PRESET_STATS or CHARACTER_PRESETS).
        gpu_profile: One of "pi5", "desktop", "cloud".

    Returns:
        Dict with keys: total_triangles, mesh_count, bone_count, estimated_time.
    """
    # Get preset stats or defaults
    preset_stats = _PRESET_STATS.get(spec_name, {
        "triangles_pi5": 12_000,
        "triangles_desktop": 35_000,
        "triangles_cloud": 90_000,
        "mesh_count": 5,
        "bone_count": 50,
    })

    # Map GPU profile to triangle key
    profile_key_map = {
        "pi5": "triangles_pi5",
        "desktop": "triangles_desktop",
        "cloud": "triangles_cloud",
    }
    triangle_key = profile_key_map.get(gpu_profile, "triangles_pi5")

    # Scale triangles — desktop profile allows more than pi5
    # Apply overrides that affect triangle count
    total_triangles = preset_stats.get(triangle_key, preset_stats.get("triangles_pi5", 12_000))

    # Adjust for GPU profile build time multiplier
    # pi5: 45s budget, desktop: 30s, cloud: 15s → scale factor
    time_multipliers = {"pi5": 1.0, "desktop": 0.67, "cloud": 0.33}
    estimated_time = 15.0 * time_multipliers.get(gpu_profile, 1.0)

    return {
        "total_triangles": total_triangles,
        "mesh_count": preset_stats.get("mesh_count", 5),
        "bone_count": preset_stats.get("bone_count", 50),
        "estimated_time": estimated_time,
    }


# ──────────────────────────────────────────────────────────────────────────────
# Stage duration simulation
# ──────────────────────────────────────────────────────────────────────────────

_STAGE_DURATIONS_PI5: dict[str, float] = {
    "clear_scene": 0.01,
    "import_base": 0.05,
    "apply_spec": 0.02,
    "integrate_stub_bones": 0.01,
    "integrate_hair_mesh": 0.03,
    "integrate_clothing_mesh": 0.02,
    "integrate_weight_paint": 0.03,
    "integrate_spring_bones": 0.01,
    "integrate_first_person": 0.01,
    "apply_vrm_humanoid": 0.02,
    "apply_vrm_metadata": 0.01,
    "apply_vrm_expressions": 0.01,
    "apply_vrm_look_at": 0.01,
    "export_vrm": 0.05,
    "post_export_validation": 0.02,
}

_SPEED_FACTORS: dict[str, float] = {
    "pi5": 1.0,
    "desktop": 0.5,
    "cloud": 0.2,
}


def _simulated_stage_duration(stage: str, gpu_profile: str) -> float:
    """Get the simulated duration for a build stage.

    Args:
        stage: Build stage name.
        gpu_profile: GPU profile name for speed scaling.

    Returns:
        Duration in seconds (very short for simulation).
    """
    base_duration = _STAGE_DURATIONS_PI5.get(stage, 0.01)
    speed_factor = _SPEED_FACTORS.get(gpu_profile, 1.0)
    # Keep simulation durations very short (ms range) so tests are fast
    return base_duration * speed_factor * 0.1


# ──────────────────────────────────────────────────────────────────────────────
# Blender-dependent function (guarded — requires Blender installed)
# ──────────────────────────────────────────────────────────────────────────────

def execute_blender_build(
    config: E2EBuildConfig,
    blender_path: str | None = None,
) -> E2EBuildResult:
    """Use the production pipeline and report counts from its actual output."""
    from hamr.core.pipeline import BuildPipeline
    from hamr.core.spec import Spec
    from hamr.export.vrm_validator import parse_vrm_bytes

    start = time.perf_counter()
    result = E2EBuildResult(False, config.spec_name, [], [], 0.0, None)
    try:
        spec = Spec.from_dict(_config_data(config))
        folder = Path(config.output_dir)
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder) as work:
            build = BuildPipeline(blender_path=blender_path).build(spec, work)
            if not build.success or not build.output_path:
                raise RuntimeError("; ".join(build.errors))
            model = parse_vrm_bytes(build.output_path.read_bytes())
            result.mesh_count = len(model["meshes"])
            result.bone_count = len(model["extensions"]["VRMC_vrm"]["humanoid"]["humanBones"])
            result.total_triangles = sum(
                model["accessors"][primitive["indices"]]["count"] // 3
                for mesh in model["meshes"] for primitive in mesh["primitives"]
                if primitive.get("mode", 4) == 4 and "indices" in primitive
            )
            if not config.cleanup:
                result.output_path = build.output_path.replace(folder / f"{config.spec_name}.vrm")
            result.artifact_count = 1
            result.stages_completed = ["clear_scene", "export_vrm"]
            result.success = True
    except Exception as exc:
        result.error = str(exc)
        result.stages_failed = ["build_execution"]
    result.build_time_seconds = time.perf_counter() - start
    return result
