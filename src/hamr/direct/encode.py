"""Frame-accurate local delivery for either renderer, with a recheckable PCM master."""

from __future__ import annotations

import errno
import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from PIL import Image

from hamr.movie import media
from hamr.movie.project import sha256

from .ambience import write_ambience
from .scene import Scene

_RATE = 48_000
_FILES = ("ambience.wav", "picture.mov", "master.mov", "preview.mp4")


def _picture(paths: list[Path], work: Path, scene: Scene) -> None:
    if len(paths) != scene.frames or not paths or paths[0].suffix not in {".ppm", ".png"}:
        raise ValueError("Expected one PPM or PNG per scene frame")
    suffix = paths[0].suffix
    # An isolated sequence includes exactly the supplied files, even across render batches.
    for index, path in enumerate(paths):
        if path.name != f"frame-{index:06d}{suffix}" or path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing, linked or out-of-order frame {index}: {path}")
        with Image.open(path, formats=[suffix[1:].upper()]) as image:
            if image.size != (scene.width, scene.height) or getattr(image, "n_frames", 1) != 1:
                raise ValueError(f"Expected a single {scene.width}x{scene.height} frame: {path}")
        try:
            os.link(path, work / path.name)
        except OSError as exc:
            if exc.errno != errno.EXDEV:
                raise
            shutil.copyfile(path, work / path.name)
    pattern = str(work).replace("%", "%%") + "/frame-%06d" + suffix
    args = [*media._FFMPEG, "-protocol_whitelist", "file", "-f", "image2", "-threads", "1"]
    args += ["-framerate", str(scene.fps), "-start_number", "0", "-start_number_range", "1"]
    args += ["-i", pattern, "-an", "-vf", "setsar=1", "-pix_fmt", "yuv420p", "-c:v", "libx264"]
    args += ["-qp", "0", "-g", "1", "-threads:v", "1", "-fps_mode", "passthrough"]
    media._run([*args, "-enc_time_base:v", f"1:{scene.fps}", str(work / "picture.mov")])


def _preview(path: Path, scene: Scene) -> dict[str, Any]:
    fields = (
        "stream=codec_name,width,height,time_base,start_pts,duration_ts,sample_rate,channels,"
        "sample_aspect_ratio:stream_side_data=rotation:stream_disposition=attached_pic:"
        "frame=media_type,pts,duration,pkt_duration,nb_samples,width,height,pix_fmt:frame_side_data="
    )
    source = media._input(path)
    probe = ["ffprobe", "-v", "error", *source, "-show_entries", fields, "-of", "json"]
    data = json.loads(media._run(probe))
    tracks = data.get("streams", [])
    if [t.get("codec_name") for t in tracks] != ["h264", "aac"]:
        raise ValueError("Expected exactly H.264 and AAC in preview.mp4")
    video, audio = tracks
    if audio.get("channels") != 2 or int(audio.get("sample_rate", 0)) != _RATE:
        raise ValueError("Expected stereo 48 kHz AAC")
    hashes = media._video(path, data, scene.frames, scene.fps, scene.width, scene.height)
    blocks = [frame for frame in data["frames"] if frame["media_type"] == "audio"]
    samples = _RATE * scene.frames // scene.fps
    media._check_clock(audio, blocks, samples, _RATE, "AAC")
    return {
        **media._report(data, hashes, scene.fps),
        "video_start_pts": video["start_pts"],
        "audio_start_pts": audio["start_pts"],
        "audio_time_base": audio["time_base"],
        "audio_duration_ts": audio["duration_ts"],
        "samples": samples,
        "channels": 2,
        "sample_rate": _RATE,
        "audio_codec": "aac",
    }


def _report(out: Path, scene: Scene, master: dict[str, Any]) -> dict[str, Any]:
    if master["channels"] != 2 or master["sample_rate"] != _RATE:
        raise ValueError("Expected a stereo 48 kHz PCM master")
    return {
        "master": master,
        "preview": _preview(out / "preview.mp4", scene),
        "files": {name: sha256(out / name) for name in _FILES},
    }


def verify_export(out: Path, scene: Scene) -> dict[str, Any]:
    """Recompute delivery evidence. Compare the result with the saved export report."""
    if out.is_symlink() or any(
        (out / name).is_symlink() or not (out / name).is_file() for name in _FILES
    ):
        raise ValueError("Missing or linked delivery file")
    master = media.verify(
        [out / "picture.mov"],
        out / "ambience.wav",
        out / "master.mov",
        counts=[scene.frames],
        fps=scene.fps,
        width=scene.width,
        height=scene.height,
    )
    return _report(out, scene, master)


def export(paths: list[Path], out: Path, scene: Scene) -> dict[str, Any]:
    """Stage and verify a PCM master and fast-start preview before no-clobber publication."""
    if out.is_symlink() or not out.is_dir():
        raise ValueError("Expected an existing delivery directory")
    if any((out / name).is_symlink() or (out / name).exists() for name in _FILES):
        raise ValueError("Delivery file already exists")
    with TemporaryDirectory(dir=out) as temp:
        work = Path(temp).resolve()
        _picture(paths, work, scene)
        wav = work / "ambience.wav"
        write_ambience(
            wav,
            start=0,
            count=_RATE * scene.frames // scene.fps,
            seed=scene.seed,
            wind=scene.look.wind,
            water=scene.look.waves,
        )
        movie = work / "master.mov"
        master = media.assemble(
            [work / "picture.mov"],
            wav,
            movie,
            counts=[scene.frames],
            fps=scene.fps,
            width=scene.width,
            height=scene.height,
        )
        args = [*media._FFMPEG, *media._input(movie), "-map", "0:v:0", "-map", "0:a:0"]
        args += ["-c:v", "libx264", "-crf", "15", "-threads:v", "1", "-pix_fmt", "yuv420p"]
        args += ["-fps_mode", "passthrough", "-c:a", "aac", "-b:a", "192k"]
        # Each legal scene frame spans a whole number of ticks at the audio sample rate.
        args += ["-movie_timescale", str(_RATE), "-movflags", "+faststart"]
        media._run([*args, str(work / "preview.mp4")])
        report = _report(work, scene, master)
        for name in _FILES:
            os.link(work / name, out / name)
        return report
