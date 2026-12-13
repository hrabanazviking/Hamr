"""Render one locked job at a time, measure, diagnose and update only selected controls."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from hamr.blender_bridge.runner import run_blender_script
from hamr.movie.project import sha256

from .inspect import assess, masks, next_edit
from .records import history, save, seal, state, stop

Data = dict[str, Any]
HERE = Path(__file__).resolve().parent


def sources() -> dict[str, str]:
    return {file: sha256(HERE / file) for file in ("capture.py", "studio.py", "casket.py")}


def blender(mode: str, src: Path, folder: Path) -> None:
    options = ["--factory-startup", "--disable-autoexec", "-t", "4"]
    if mode == "finish":
        options.append(str(src.resolve()))
    result = run_blender_script(
        HERE / "capture.py",
        script_args=[mode, str(src.resolve()), str(folder.resolve())],
        blender_args=options,
        timeout=1800,
    )
    if not result.success:
        raise ValueError("Local Blender failure " + (result.stdout + result.stderr)[-1700:])
    save(folder / "runtime.json", {"elapsed": result.elapsed, "device": "Cycles CPU", "threads": 4})


def take(root: Path, brief: Data, entries: list[Data], change: Data) -> None:
    label = f"r{len(entries) + 1:02}"
    if len(entries) >= brief["limits"]["max_rounds"]:
        raise ValueError("Repair budget exhausted")
    prior = entries[-1]["pin"] if entries else sha256(root / "brief.json")
    request = {**change, "parent": prior, "source": sources()}
    if entries and entries[-1]["request"]["source"] != request["source"]:
        raise ValueError("Renderer changed during a locked comparison. Start a fresh test.")
    with TemporaryDirectory(dir=root, prefix=".render-") as temp:
        folder = Path(temp)
        save(folder / "request.json", request)
        blender("build", folder / "request.json", folder)
        if sources() != request["source"]:
            raise ValueError("Renderer changed during capture")
        masks(root, folder, brief)
        report = assess(root, folder, brief)
        save(folder / "report.json", report)
        if (root / label).exists():
            raise ValueError("Version already exists")
        folder.rename(root / label)
    seal(root / label, prior)


def run(root: Path, one: bool = False, note: str | None = None) -> Data:
    """Operate on a fresh brief or resume at a sealed iteration boundary."""
    while True:
        brief, entries = history(root)
        if stop(brief, entries):
            return state(root)
        if not entries:
            if note is not None:
                raise ValueError("Inspect a fitted candidate before polishing")
            change = {"params": brief["initial"], "diagnosis": ["Initial build"], "changes": {}}
        else:
            last = entries[-1]
            params = last["request"]["params"]
            if note is not None:
                if (
                    last["report"]["failed"]
                    or params["finish"] != "draft"
                    or len(note.strip()) < 16
                ):
                    raise ValueError("A fitted draft and a specific visual diagnosis are required")
                change = {
                    "params": {**params, "finish": "atelier"},
                    "changes": {"finish": "atelier"},
                    "diagnosis": [note],
                    "inspected": last["pin"],
                }
            elif not last["report"]["failed"]:
                return state(root)
            else:
                selected = next_edit(last["report"], params, brief)
                if not selected:
                    return {**state(root), "status": "manual_diagnosis_required"}
                change = selected
        take(root, brief, entries, change)
        if one or note is not None:
            return state(root)
