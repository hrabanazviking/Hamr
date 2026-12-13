"""Portable, offline conditioning material for another artist or a local model."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from PIL import Image

from .assets import checked, write_json
from .project import read_json, sha256
from .workflow import Movie


def handoff(movie: Movie, shot_id: str) -> dict[str, Any]:
    shot = movie.select(shot_id)[0]
    item = movie.describe(shot)
    if item["status"] != "accepted":
        raise ValueError("Handoff requires an accepted candidate")
    token = item["candidate"]
    target = movie.root / "handoffs" / token
    registry = movie.state.setdefault("handoffs", {})
    if token in registry:
        if target.is_symlink():
            raise ValueError("Unexpected handoff symlink")
        for name, digest in registry[token].items():
            checked(target / name, digest)
        return {"path": str(target), "reused": True, "files": registry[token]}
    if target.exists():
        raise ValueError(f"Unregistered handoff: {target}")
    packet = read_json(movie.root / item["request"])
    indices = sorted({0, (shot.end - shot.start) // 2, shot.end - shot.start - 1})
    with TemporaryDirectory(dir=movie.root) as work:
        folder = Path(work) / "shot"
        folder.mkdir()
        shutil.copyfile(item["clip"], folder / "motion.mov")
        checked(folder / "motion.mov", item["sha256"])
        expression = "+".join(f"eq(n\\,{i})" for i in indices)
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-xerror",
                "-n",
                "-protocol_whitelist",
                "file",
                "-f",
                "mov",
                "-i",
                "motion.mov",
                "-vf",
                f"select={expression}",
                "-fps_mode",
                "passthrough",
                "-threads",
                "1",
                "plate-%02d.png",
            ],
            cwd=folder,
            timeout=180,
            check=True,
        )
        plates = {}
        for n, frame in enumerate(indices, 1):
            name = f"plate-{n:02d}.png"
            with Image.open(folder / name) as image:
                image.load()
                if image.size != (movie.p.width, movie.p.height):
                    raise ValueError("Wrong reference frame size")
            plates[name] = frame
        for track, info in packet["audio"].items():
            destination = folder / (track + ".wav")
            shutil.copyfile(movie.root / info["path"], destination)
            checked(destination, info["sha256"])
            info["path"] = destination.name
        character = packet["character"]
        shutil.copyfile(
            movie.root / "assets" / (character["spec_sha256"] + ".yaml"), folder / "character.yaml"
        )
        character["spec"] = "character.yaml"
        controls = packet["shot"].get("portrait_controls", {})
        references = (
            character["references"] + packet["shot"]["references"] + list(controls.values())
        )
        for view in packet["shot"].get("rebuild", {}).get("nine_view", []):
            references.append(view["image"])
        for index, ref in enumerate(references):
            source = movie.root / "assets" / (ref["sha256"] + ".image")
            with Image.open(source) as image:
                name = f"ref-{index:02d}.{image.format.lower()}"
            shutil.copyfile(source, folder / name)
            ref["path"] = name
        if "rebuild" in packet["shot"]:
            report = packet["shot"]["rebuild"].get("camera_report")
            if report:
                report["path"] = "cameras.json"
                shutil.copyfile(
                    movie.root / "assets" / (report["sha256"] + ".json"), folder / "cameras.json"
                )
            for scene in ("baseline", "rebuilt"):
                ref = packet["shot"]["rebuild"][scene]
                ref["path"] = scene + ".blend"
                shutil.copyfile(
                    movie.root / "assets" / (ref["sha256"] + ".blend"), folder / ref["path"]
                )
        if "compiled" in packet:
            packet["compiled"]["assets"] = {
                "spec": "character.yaml",
                "references": character["references"] + packet["shot"]["references"],
            }
        if item["source"] == "import":
            packet["shot"]["source"]["clip"]["path"] = "motion.mov"
        write_json(
            folder / "brief.json",
            {
                **packet,
                "candidate": token,
                "motion": "motion.mov",
                "motion_sha256": item["sha256"],
                "plate_frames": plates,
                "review": item["review"],
                "transport": "offline",
                "prompt": packet.get("compiled", {}).get(
                    "prompt", f"{character['canon']} {shot.direction}"
                ),
            },
        )
        files = {f.name: sha256(f) for f in sorted(folder.iterdir())}
        folder.rename(target)
    registry[token] = files
    movie.save()
    return {"path": str(target), "reused": False, "files": files}
