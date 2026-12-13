"""
Pipeline — The full forge pipeline orchestrator.

Spec → Validate → JSON → Blender → VRM.

The pipeline ties every forge together. It never opens a GUI.
It speaks to Blender through the command line, like a völva speaking to the beyond.
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hamr.blender_bridge.runner import (
    BlenderResult,
    get_blender_version,
    resolve_blender,
    run_blender_script,
    run_inline_script,
)
from hamr.core.builder import _resolve_forges
from hamr.core.errors import BuildError, ExportError, HamrError
from hamr.core.portrait_spec import resolve as resolve_portrait
from hamr.core.spec import Spec
from hamr.export.vrm_validator import parse_vrm_bytes

DEFAULT_BASE = "builtin" if sys.platform == "darwin" else None
BUILD_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_avatar.py"


@dataclass
class PipelineResult:
    """Result from a full pipeline run."""

    success: bool
    spec_path: Path
    output_path: Path | None = None
    elapsed: float = 0.0
    blender_result: BlenderResult | None = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def output_size_mb(self) -> float | None:
        if self.output_path and self.output_path.exists():
            return self.output_path.stat().st_size / (1024 * 1024)
        return None

    def __repr__(self) -> str:
        status = "✓" if self.success else "✗"
        size = f"{self.output_size_mb:.1f}MB" if self.output_size_mb else "?"
        return f"PipelineResult({status} {size} {self.elapsed:.1f}s)"


class BuildPipeline:
    """
    The full forge pipeline orchestrator.

    Usage:
        pipeline = BuildPipeline()
        result = pipeline.build("character.yaml", output_dir="output/")
        if result.success:
            print(f"Built: {result.output_path}")
    """

    def __init__(
        self,
        blender_path: str | None = None,
        blender_timeout: int = 600,
        blender_args: list[str] | None = None,
        keep_temp: bool = False,
    ) -> None:
        """
        Initialize the build pipeline.

        Args:
            blender_path: Override path to Blender executable.
            blender_timeout: Maximum seconds for Blender subprocess.
            blender_args: Additional Blender CLI arguments.
            keep_temp: Keep temporary files after build (for debugging).
        """
        self.blender_path = blender_path
        self.blender_timeout = blender_timeout
        self.blender_args = blender_args or []
        self.keep_temp = keep_temp

    def build(
        self,
        spec_path: str | Path | Spec,
        output_dir: str | Path,
        format: str = "vrm",
        base_mesh: str | Path | None = None,
        validate: bool = True,
        max_tex: int = 0,
        force_over_budget: bool = False,
        max_triangles: int = 0,
    ) -> PipelineResult:
        """Build in isolation. Only publish a fresh, verified output."""
        start = time.perf_counter()
        source = Path(spec_path.character.name) if isinstance(spec_path, Spec) else Path(spec_path)
        result = PipelineResult(success=False, spec_path=source)
        try:
            spec = spec_path if isinstance(spec_path, Spec) else Spec.from_yaml(source)
        except Exception as exc:
            result.errors.append(f"Spec parse error: {exc}")
            result.elapsed = time.perf_counter() - start
            return result

        try:
            if not BUILD_SCRIPT.is_file():
                raise BuildError(f"Build script not found: {BUILD_SCRIPT}")
            base_mesh = base_mesh or DEFAULT_BASE
            suffix = "vrm" if format == "vrm1" else format
            if suffix not in {"vrm", "glb", "blend"}:
                raise ValueError(f"Unsupported format: {format}")
            name = spec.character.name.strip().replace(" ", "_").lower()
            if not name or "/" in name or "\\" in name or name in {".", ".."}:
                raise ValueError("Character name must be a single file name")
            destination = Path(output_dir) / f"{name}.{suffix}"
            destination.parent.mkdir(parents=True, exist_ok=True)
            if base_mesh and Path(base_mesh).resolve() == destination.resolve():
                raise ValueError("Choose a different output directory to preserve the base mesh")
            with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".hamr-") as work:
                stage = Path(work).resolve()
                payload = spec.character.to_dict()
                resolve_portrait(payload, base_mesh, suffix)
                if max_triangles and not force_over_budget:
                    payload["_triangle_limit"] = max_triangles
                if base_mesh not in ("builtin", "portrait"):
                    payload["forge_config"] = _resolve_forges(spec.character)
                spec_file = stage / "spec.json"
                spec_file.write_text(json.dumps(payload, indent=2))
                if self.keep_temp:
                    (destination.parent / f".hamr_{name}_spec.json").write_bytes(
                        spec_file.read_bytes()
                    )
                output = stage / destination.name
                args = ["--spec", str(spec_file), "--output", str(output)]
                if base_mesh:
                    args += ["--base", str(base_mesh)]
                if max_tex > 0:
                    args += ["--max-tex", str(max_tex)]
                flags = ["--factory-startup"] if base_mesh in ("builtin", "portrait") else []
                proc = run_blender_script(
                    BUILD_SCRIPT,
                    script_args=args,
                    blender_path=self.blender_path,
                    blender_args=flags + self.blender_args,
                    timeout=self.blender_timeout,
                )
                result.blender_result = proc
                if not proc.success:
                    log = proc.stderr.strip() or proc.stdout.strip()
                    # Keep the traceback on blender_result, surface the actual cause.
                    detail = next(
                        (
                            line
                            for line in reversed(log.splitlines())
                            if line.startswith(
                                (
                                    "[hamr_build] ERROR:",
                                    "RuntimeError:",
                                    "ValueError:",
                                    "FileNotFoundError:",
                                )
                            )
                        ),
                        log[-1200:],
                    )
                    raise BuildError(f"Blender build failed (exit {proc.exit_code}): {detail}")
                if not output.is_file():
                    raise ExportError(f"Blender did not create {destination.name}")
                if suffix == "blend":
                    with output.open("rb") as stream:
                        if stream.read(7) != b"BLENDER":
                            raise ExportError("Invalid Blender file")
                else:
                    model = parse_vrm_bytes(output.read_bytes())
                    if not model.get("meshes"):
                        raise ExportError("Export contains no meshes")
                    if suffix == "vrm" and "VRMC_vrm" not in model.get("extensions", {}):
                        raise ExportError("Missing VRM 1.0 extension")
                output.replace(destination)
                result.output_path = destination
                result.success = True
        except (OSError, ValueError, HamrError) as exc:
            result.errors.append(str(exc))
        result.elapsed = time.perf_counter() - start
        return result

    def validate_only(self, spec_path: str | Path) -> list[str]:
        """Validate a spec without building. Returns list of error messages."""
        try:
            Spec.from_yaml(spec_path)
        except Exception as e:
            return [str(e)]
        return []

    def check_environment(self) -> dict[str, Any]:
        """
        Check the build environment for readiness.

        Returns a dict with status of:
            - blender_available: bool
            - blender_version: str | None
            - vrm_addon: bool | None (None = cannot check without Blender)
            - mblab_addon: bool | None
            - build_script: bool
        """
        version = get_blender_version(self.blender_path)
        result = {
            "blender_path": resolve_blender(self.blender_path),
            "blender_available": version is not None,
            "blender_version": version,
            "build_script": BUILD_SCRIPT.is_file(),
        }
        if version:
            result.update(self._check_blender_addons())
        return result

    def _check_blender_addons(self) -> dict[str, Any]:
        check_script = """
import json
from hamr.scripts.build_avatar import addon_names
from hamr.scripts.cycles_device import metal_devices
report = {k: bool(v) for k, v in addon_names().items()}
report["metal_devices"] = [d.name for d in metal_devices()]
print("HAMR_ADDON_CHECK:" + json.dumps(report))
"""
        result = run_inline_script(check_script, timeout=30, blender_path=self.blender_path)
        for line in result.stdout.splitlines():
            if line.startswith("HAMR_ADDON_CHECK:"):
                names: dict[str, Any] = json.loads(line.split(":", 1)[1])
                return names
        return {"vrm_addon": None, "mblab_addon": None}
