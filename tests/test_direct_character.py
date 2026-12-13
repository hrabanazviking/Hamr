"""The packet is local input. Its geometry, clock and captured frames must remain paired."""

import json
from pathlib import Path

import pytest
from PIL import Image

from hamr.direct.character import Brief, images, registered
from hamr.movie.project import sha256


def fixture():
    shot = dict(
        frame=1,
        width=128,
        height=96,
        span=0.25,
        center=[0, 0, 1],
        angle=0,
        blink=0.5,
        head=0,
        ids=False,
    )
    return dict(
        version="astrally.character/1",
        rig="Actor",
        bone="Neck",
        face="Head",
        keys=["Close L", "Close R"],
        fps=25,
        shots=[shot],
        source_sha256="0" * 64,
    )


@pytest.mark.parametrize(
    "patch",
    [
        dict(blink=1.01),
        dict(width=65),
        dict(head=-36),
        dict(code="abc"),
        dict(angle=float("nan")),
        dict(span=0),
    ],
)
def test_bad_shot(patch):
    d = fixture()
    d["shots"][0].update(patch)
    with pytest.raises(ValueError):
        Brief.model_validate(d)


def test_pinned_stream(tmp_path: Path):
    def save(name, obj):
        (tmp_path / name).write_text(json.dumps(obj))

    scene = tmp_path / "actor.blend"
    scene.write_bytes(b"fixture")
    data = fixture()
    data["source_sha256"] = sha256(scene)
    save("job.json", dict(scene=str(scene), brief=data))
    packet = tmp_path / "000.bin"
    packet.write_bytes(b"first")
    rows = [dict(shot=data["shots"][0], digest=sha256(packet))]
    save("geometry.json", dict(frames=rows))
    save("lock.json", {f: sha256(tmp_path / f) for f in ["job.json", "geometry.json"]})
    assert registered(tmp_path) == rows
    packet.write_bytes(b"replacement")
    with pytest.raises(ValueError, match="stale geometry"):
        registered(tmp_path)
    scene.write_bytes(b"changed")
    with pytest.raises(ValueError, match="source mismatch"):
        registered(tmp_path)


def test_stale_visible_and_missing_id(tmp_path: Path):
    base = tmp_path / "metal"
    base.mkdir()
    (tmp_path / "lock.json").write_text("{}")
    row = dict(index=0, seconds=0.01, gpu_ms=2, triangles=21, status="completed")
    proof = dict(device="fixture", engine="metal", frames=[row])
    (base / "proof.json").write_text(json.dumps(proof))
    pixels = bytearray([28, 38, 48, 255] * 64 * 64)
    pixels[0:3] = b"\xff" * 3
    (base / "000.rgba").write_bytes(pixels)
    rows = [dict(triangles=21, shot=dict(width=64, height=64, ids=True))]
    with pytest.raises(FileNotFoundError):
        images(tmp_path, "metal", rows, True)
    (base / "000-id.rgba").write_bytes(pixels)
    assert images(tmp_path, "metal", rows, True) == proof
    assert images(tmp_path, "metal", rows) == proof
    image = Image.open(base / "000.png").copy()
    image.putpixel((1, 1), (90, 90, 90))
    image.save(base / "000.png")
    with pytest.raises(ValueError, match="stale metal frame"):
        images(tmp_path, "metal", rows)
    row["gpu_ms"] = 0
    (base / "proof.json").write_text(json.dumps(proof))
    with pytest.raises(ValueError, match="GPU receipt"):
        images(tmp_path, "metal", rows)
