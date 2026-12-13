"""Storyboards and independent review notes derived from measured sample times."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, ImageOps


def _time(seconds: float) -> str:
    minutes, ms = divmod(round(seconds * 1000), 60000)
    return f"{minutes:02d}:{ms // 1000:02d}.{ms % 1000:03d}"


def _font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    for family in ("Menlo.ttc", "DejaVuSansMono.ttf"):
        try:
            return ImageFont.truetype(family, size)
        except OSError:
            pass
    return ImageFont.load_default()


def storyboard(folder: Path, report: dict[str, Any]) -> list[str]:
    """Write up to eight shots per sheet, preserving the displayed aspect ratio."""
    title, label, small = _font(22), _font(16), _font(14)
    names: list[str] = []
    shots = report["shots"]
    ink, muted, accent = "#f0f3f6", "#adbac9", "#82dfc3"
    for offset in range(0, len(shots), 8):
        rows = shots[offset : offset + 8]
        board = Image.new("RGB", (1112, 100 + 270 * len(rows)), "#10161e")
        draw = ImageDraw.Draw(board)
        draw.text((24, 20), "HAMR  /  REFERENCE VIDEO", accent, font=title)
        mode = report["segmentation"]["mode"].upper()
        key = report["source"]["sha256"][:12]
        count = "1 SHOT" if len(shots) == 1 else f"{len(shots)} SHOTS"
        draw.text(
            (1088, 24),
            f"{key}   /   {mode}   /   {count}",
            muted,
            font=label,
            anchor="ra",
        )
        for column, heading in enumerate(("FIRST", "MIDPOINT", "LAST")):
            draw.text((24 + 360 * column, 66), heading, muted, font=small)
        for row, shot in enumerate(rows):
            y = 93 + row * 270
            draw.line((24, y, 1088, y), fill="#314250")
            start, end = shot["start_s"], shot["end_s"]
            draw.text(
                (24, y + 10), f"{shot['id']}   {_time(start)} - {_time(end)}", ink, font=label
            )
            draw.text((1088, y + 10), f"{end - start:.3f} s", accent, font=label, anchor="ra")
            for column, role in enumerate(("first", "mid", "last")):
                sample = shot["samples"][role]
                x = 24 + column * 360
                with Image.open(folder / sample["path"]) as still:
                    tile = ImageOps.pad(still.convert("RGB"), (344, 194), color="#080b11")
                    board.paste(tile, (x, y + 38))
                caption = f"{_time(sample['time_s'])}   /   frame {sample['frame']}"
                draw.text((x, y + 240), caption, muted, font=small)
        name = "storyboard.png" if not offset else f"storyboard-{len(names) + 1:02d}.png"
        board.save(folder / name)
        names.append(name)
    return names


def brief(report: dict[str, Any]) -> str:
    """Keep evidence, segmentation and optional creative judgments distinct."""
    measured, cuts = report["measured"], report["segmentation"]
    video, audio = measured["video"], measured["audio"]
    lines = [
        "# Reference review",
        "",
        "## Measured media",
        "",
        f"Source SHA-256 `{report['source']['sha256']}`",
        "",
        f"{video['codec_name']} · {video['width']}×{video['height']} coded pixels · "
        f"{measured['decoded_frames']} decoded frames · {measured['duration_s']:.3f} s · "
        f"average rate {video['avg_frame_rate']} · time base {video['time_base']}",
        "",
    ]
    if audio is None:
        lines.append("No audio stream.")
    else:
        track = measured["audio_streams"][0]
        lufs, peak = audio["integrated_lufs"], audio["true_peak_dbtp"]
        level = f"{lufs} LUFS" if lufs is not None else "integrated loudness unavailable"
        volume = f"{peak} dBTP" if peak is not None else "no finite true peak"
        lines.append(
            f"Audio stream {track['index']} · {track['codec_name']} · {track['sample_rate']} Hz · "
            f"{track['channels']} ch · {level} · {volume} · "
            f"{len(audio['silence'])} silence intervals (−40 dB for ≥0.25 s)."
        )
    method = {
        "single": "Single shot requested.",
        "manual": "Manual cuts snapped forward to displayed frames.",
        "estimated": f"Review each scene score ≥ {cuts.get('threshold')} against playback.",
    }[cuts["mode"]]
    lines += [
        "",
        f"## Shot boundaries ({cuts['mode']})",
        "",
        f"{method} End frames and times are exclusive.",
        "",
        " · ".join(f"[Sheet {i}]({p})" for i, p in enumerate(report["storyboards"], 1)),
        "",
        "| Shot | In | Out | First | Midpoint | Last |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for shot in report["shots"]:
        links = " | ".join(
            f"[{sample['frame']}]({sample['path']})" for sample in shot["samples"].values()
        )
        lines.append(
            f"| {shot['id']} | {_time(shot['start_s'])} | {_time(shot['end_s'])} | {links} |"
        )
    lines += [
        "",
        "## Independent review",
        "",
        "Compare with the accepted reference before reading other notes. Play through each "
        "boundary and check motion between the stills. Grade realism only if requested. "
        "For anime, check approved shapes, acting, timing and line continuity.",
        "",
        "| Reviewer | Shot / time | Category | Reference | Visible or audible symptom | "
        "One change and pass criterion |",
        "| --- | --- | --- | --- | --- | --- |",
        "| | | | | | |",
        "",
        "## Suggested direction for a new take",
        "",
        "Treat the shot lengths as a draft edit. Record your own keywords for composition, "
        "camera start and end, lighting, palette and sound. Send accepted notes to the "
        "Hamr movie author. Original prompts and production settings are unknown.",
        "",
        "Retest only the flagged shot. Stop on acceptance or after two retries, whichever "
        "comes first. Honor any smaller project budget and flag unresolved issues.",
        "",
    ]
    return "\n".join(lines)
