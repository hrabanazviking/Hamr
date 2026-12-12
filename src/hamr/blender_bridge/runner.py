"""
Blender Bridge — Headless subprocess runner for Hamr.

Runs Blender in background mode, executes Python scripts,
captures stdout/stderr, and returns structured results.

The bridge never opens a GUI. It speaks to Blender through
the command line, like a völva speaking to the beyond.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

logger = logging.getLogger("hamr.blender_bridge.runner")


# A wheel shares its directory with native packages built for the host Python.
# Expose only Hamr so Blender retains its own NumPy and other binary modules.
BLENDER_IMPORT = f"""
import importlib.util
import sys
if "hamr" not in sys.modules:
    spec = importlib.util.spec_from_file_location(
        "hamr", {str(Path(__file__).resolve().parents[1] / "__init__.py")!r}
    )
    package = importlib.util.module_from_spec(spec)
    sys.modules["hamr"] = package
    spec.loader.exec_module(package)
"""


def resolve_blender(blender_path: str | Path | None = None) -> str:
    """Prefer explicit overrides, then PATH, then standard macOS app locations."""
    override = blender_path or os.environ.get("BLENDER_PATH")
    if override:
        path = Path(override).expanduser()
        if path.suffix.lower() == ".app":
            return str(path / "Contents/MacOS/Blender")
        return os.path.expanduser(str(override))
    found = shutil.which("blender")
    if found:
        return found
    if sys.platform == "darwin":
        for root in (Path("/Applications"), Path.home() / "Applications"):
            binary = root / "Blender.app/Contents/MacOS/Blender"
            if os.access(binary, os.X_OK):
                return str(binary)
    return "blender"


class BlenderResult:
    """Structured result from a Blender subprocess run."""

    def __init__(
        self,
        exit_code: int,
        stdout: str,
        stderr: str,
        elapsed: float,
        output_files: list[str] | None = None,
    ) -> None:
        self.exit_code = exit_code
        self.stdout = stdout
        self.stderr = stderr
        self.elapsed = elapsed
        self.output_files = output_files or []

    @property
    def success(self) -> bool:
        return self.exit_code == 0

    def __repr__(self) -> str:
        status = "✓" if self.success else "✗"
        return f"BlenderResult({status} exit={self.exit_code} time={self.elapsed:.1f}s)"


def run_blender_script(
    script_path: str | Path,
    script_args: list[str] | None = None,
    blender_args: list[str] | None = None,
    timeout: int = 600,
    env: dict[str, str] | None = None,
    blender_path: str | Path | None = None,
) -> BlenderResult:
    """
    Run a Python script inside headless Blender.

    Args:
        script_path: Path to the Python script to run inside Blender.
        script_args: Arguments to pass to the script (after --).
        blender_args: Additional Blender arguments (e.g., --addons).
        timeout: Maximum seconds to wait. Default 600 (10 minutes).
        env: Extra environment variables.

    Returns:
        BlenderResult with exit code, output, and timing.
    """
    script_path = Path(script_path)
    if not script_path.exists():
        raise FileNotFoundError(f"Blender script not found: {script_path}")

    cmd = [
        resolve_blender(blender_path or (env or {}).get("BLENDER_PATH")),
        "--background",
        "--python-exit-code",
        "1",
        "--python-expr",
        BLENDER_IMPORT,
        *(blender_args or []),
        "--python",
        str(script_path),
    ]

    if script_args:
        cmd.append("--")
        cmd.extend(script_args)

    # Environment
    run_env = os.environ.copy()
    run_env["BLENDER_VRM_AUTOMATIC_LICENSE_CONFIRMATION"] = "true"
    if env:
        run_env.update(env)

    logger.info(f"Running Blender: {' '.join(cmd)}")
    start = time.time()

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=run_env,
        )
        elapsed = time.time() - start
        return BlenderResult(
            exit_code=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
            elapsed=elapsed,
        )
    except subprocess.TimeoutExpired:
        elapsed = time.time() - start
        logger.error(f"Blender timed out after {elapsed:.1f}s")
        return BlenderResult(
            exit_code=-1,
            stdout="",
            stderr=f"Process timed out after {timeout}s",
            elapsed=elapsed,
        )
    except Exception as e:
        elapsed = time.time() - start
        logger.error(f"Blender process failed: {e}")
        return BlenderResult(
            exit_code=-2,
            stdout="",
            stderr=str(e),
            elapsed=elapsed,
        )


def run_inline_script(
    python_code: str,
    timeout: int = 600,
    env: dict[str, str] | None = None,
    blender_path: str | Path | None = None,
) -> BlenderResult:
    """
    Run inline Python code inside headless Blender.

    Writes the code to a temporary file and runs it.
    Useful for quick operations that don't warrant a full script file.
    """
    import tempfile

    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, prefix="hamr_") as f:
        f.write(python_code)
        temp_path = f.name

    try:
        return run_blender_script(temp_path, timeout=timeout, env=env, blender_path=blender_path)
    finally:
        Path(temp_path).unlink(missing_ok=True)


def check_blender_available(blender_path: str | Path | None = None) -> bool:
    return get_blender_version(blender_path) is not None


def get_blender_version(blender_path: str | Path | None = None) -> str | None:
    try:
        result = subprocess.run(
            [resolve_blender(blender_path), "--version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(r"(?m)^Blender (\d+\.\d+(?:\.\d+)?)", result.stdout)
    return match[1] if result.returncode == 0 and match else None
