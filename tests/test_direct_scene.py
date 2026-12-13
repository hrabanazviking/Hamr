"""Authoring limits and absolute-frame inputs shared by the two shore renderers."""

from __future__ import annotations

import json
import math
from typing import Any

import pytest
from pydantic import ValidationError

from hamr.direct.scene import Scene, example, packet


def _scene(**updates: Any) -> Scene:
    return Scene.model_validate({**example().model_dump(), **updates})


def test_example_round_trip_and_capacity() -> None:
    scene = example()
    assert scene == example() == Scene.model_validate_json(scene.model_dump_json())
    assert (scene.schema_version, scene.name) == ("astrally.shore/1", "First Light")
    assert (scene.seed, scene.fps, scene.frames, scene.time_origin) == (815, 24, 72, 3.5)
    assert (scene.width, scene.height, scene.mock_width, scene.mock_height) == (1280, 720, 512, 288)
    assert (scene.mock_start, scene.mock_count, scene.view.hfov) == (32, 8, 61)
    assert (len(scene.rocks), len(scene.grasses), len(scene.pines)) == (12, 8, 40)
    assert [ridge[0] for ridge in scene.ridges] == [23, 38, 63, 97]
    assert all(len(ridge) == 44 for ridge in scene.ridges)


@pytest.mark.parametrize("fps", [24, 25, 30, 48, 50, 60])
def test_absolute_frame_clock_at_supported_rates(fps: int) -> None:
    scene = _scene(fps=fps, frames=600, mock_start=576, mock_count=24, seed=65535)
    shot = packet(scene, 599, 1, mock=False)
    assert shot["start"] == 599 and shot["count"] == 1 and shot["fps"] == fps
    assert 48000 % fps == 0
    assert shot["uniforms"][0][7] == scene.time_origin + 599 / fps
    assert shot["uniforms"][0][30] == 65535


def test_minimum_scene_and_pixel_budget() -> None:
    scene = _scene(
        width=64,
        height=64,
        mock_width=64,
        mock_height=64,
        frames=3,
        mock_start=0,
        mock_count=3,
        seed=0,
        time_origin=0,
        rocks=[],
        grasses=[],
        pines=[],
    )
    job = packet(scene, 0, 3, mock=True)
    assert job["sigma"] == 0.5
    assert job["uniforms"][0][32:36] == [0, 0, 0, 4]
    assert not any(job["uniforms"][0][220:])
    budget = _scene(width=3840, height=540, mock_width=1920, mock_height=270)
    assert packet(budget, 0, 1, mock=False)["sigma"] == 16


@pytest.mark.parametrize(
    "updates",
    [
        {"width": 62, "height": 62, "mock_width": 62, "mock_height": 62},
        {"width": 65, "height": 65, "mock_width": 65, "mock_height": 65},
        {"width": 3842, "height": 64, "mock_width": 3842, "mock_height": 64},
        {"width": 3840, "height": 542, "mock_width": 3840, "mock_height": 542},
        {"mock_width": 1920, "mock_height": 1080},
        {"mock_height": 290},
        {"fps": 23},
        {"fps": 29.97},
        {"fps": "24"},
        {"fps": 61},
        {"seed": -1},
        {"seed": 65536},
        {"seed": True},
        {"frames": 2},
        {"frames": 601},
        {"mock_count": 2},
        {"mock_count": 25},
        {"mock_start": -1},
        {"mock_start": 65},
        {"time_origin": math.nan},
        {"time_origin": -0.001},
        {"time_origin": 3600.01},
        {"schema_version": "astrally.shore/2"},
        {"unexpected": True},
    ],
)
def test_invalid_scene(updates: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _scene(**updates)


@pytest.mark.parametrize("key", ["rocks", "grasses", "pines", "ridges"])
def test_reject_overflow_into_the_next_uniform_region(key: str) -> None:
    values = example().model_dump()[key]
    with pytest.raises(ValidationError):
        _scene(**{key: [*values, values[0]]})


@pytest.mark.parametrize(
    "section,field,value",
    [
        ("view", "hfov", 15),
        ("view", "hfov", 110),
        ("view", "hfov", math.nan),
        ("view", "eye", [0, -4, 0.049]),
        ("view", "end_eye", [0, 0, 0]),
        ("view", "aim", [0, -3.95, 1]),
        ("view", "end_aim", [0, -4, 1]),
        ("light", "sun", [0, 0, 0]),
        ("light", "sun", [1, 1, -0.1]),
        ("look", "wind", math.inf),
        ("look", "waves", -0.1),
        ("look", "rock", [1, 1]),
    ],
)
def test_invalid_camera_light_or_material(section: str, field: str, value: Any) -> None:
    data = example().model_dump()
    data[section][field] = value
    with pytest.raises(ValidationError):
        Scene.model_validate(data)


@pytest.mark.parametrize(
    "index,value",
    [
        (0, -3.76),  # Ahead of the starting camera, level with the ending camera.
        (1, 24.3),
        (2, -25),
        (3, -0.001),
        (43, 300.01),
        (43, math.nan),
    ],
)
def test_invalid_ridge_station(index: int, value: float) -> None:
    ridges = example().ridges
    ridges[0][index] = value
    with pytest.raises(ValidationError):
        _scene(ridges=ridges)


def test_ordered_ridges_and_exact_station_count() -> None:
    a, b, c, d = example().ridges
    for invalid in ([a, b, c], [a, a, c, d], [a, c, b, d], [a[:-1], b, c, d], [a, b, c, [*d, 0]]):
        with pytest.raises(ValidationError):
            _scene(ridges=invalid)


@pytest.mark.parametrize(
    "start,count,mock",
    [
        (-1, 1, False),
        (0, 0, True),
        (71, 2, False),
        (72, 1, True),
        (True, 1, False),
        (0, True, False),
        (1.5, 1, False),
        (0, 1.5, True),
        (0, 1, "false"),
    ],
)
def test_invalid_packet_request(start: Any, count: Any, mock: Any) -> None:
    with pytest.raises(ValueError):
        packet(example(), start, count, mock=mock)


def test_preview_full_and_resumed_rows_match_except_sample_budget() -> None:
    scene = example()
    start, count = scene.mock_start, scene.mock_count
    whole = packet(scene, 0, scene.frames, mock=False)
    part = packet(scene, start, count, mock=False)
    preview = packet(scene, start, count, mock=True)
    assert part["uniforms"] == whole["uniforms"][start : start + count]
    assert (preview["width"], preview["height"]) == (scene.mock_width, scene.mock_height)
    assert (part["width"], part["height"]) == (scene.width, scene.height)
    for job in (preview, part):
        assert set(job) == {"width", "height", "start", "count", "sigma", "fps", "uniforms"}
        assert job["sigma"] == job["width"] / 240
        assert (job["start"], job["count"], job["fps"]) == (start, count, scene.fps)
        assert len(job["uniforms"]) == count
        assert json.loads(json.dumps(job, allow_nan=False)) == job
    for low, high in zip(preview["uniforms"], part["uniforms"], strict=True):
        assert (low[35], high[35]) == (4, 12)
        assert low[:35] == high[:35] and low[36:] == high[36:]
    first, last = whole["uniforms"][0], whole["uniforms"][-1]
    view = scene.view
    assert first[:7] == [*view.eye, view.hfov, *view.aim]
    assert last[:7] == pytest.approx([*view.end_eye, view.hfov, *view.end_aim])
    assert all(len(row) == 512 and row[8:] == first[8:] for row in whole["uniforms"])


def test_uniform_regions_preserve_every_authored_station() -> None:
    scene = example()
    row = packet(scene, 0, 1, mock=False)["uniforms"][0]
    light, look = scene.light, scene.look
    assert row[12:16] == [*light.color, light.ev]
    assert row[20:24] == [*look.rock, look.wetness]
    assert row[24:28] == [*light.fog, light.density]
    assert row[32:36] == [12, 8, 40, 12]
    assert row[36:40] == [*light.sky, 0]
    assert row[40:56] == [v for ridge in scene.ridges for v in (*ridge[:3], 0)]
    assert row[56:220] == [h for ridge in scene.ridges for h in ridge[3:]]
    for i, rock in enumerate(scene.rocks):
        assert row[220 + 8 * i : 228 + 8 * i] == [
            *rock.center,
            rock.yaw,
            *rock.half_size,
            scene.seed + 19 * i,
        ]
    assert row[316:348] == [v for g in scene.grasses for v in (*g.base, g.height)]
    assert row[348:508] == [v for p in scene.pines for v in (*p.base, p.height)]
    assert row[508:512] == [0] * 4


def test_alternate_input_changes_motion_light_and_surface_controls() -> None:
    data = example().model_dump()
    data.update(frames=5, mock_start=2, mock_count=3, seed=17, time_origin=12, fps=25)
    data["view"].update(
        eye=[0, 0, 1], end_eye=[32, 0, 1], aim=[0, 10, 1], end_aim=[0, 10, 33], hfov=109.99
    )
    data["light"].update(sun=[0, 3, 4], energy=7, bloom=0.8)
    data["look"].update(wind=0, waves=1, water=[0.1, 0.2, 0.3], roughness=0.7)
    data["ridges"][-1][-1] = 300
    scene = Scene.model_validate(data)
    row = packet(scene, 1, 1, mock=False)["uniforms"][0]
    # At one quarter of the move, cubic ease has travelled 5/32. Time stays linear.
    assert row[:8] == pytest.approx([5, 0, 1, 109.99, 0, 10, 6, 12.04])
    assert row[8:12] == pytest.approx([0, 0.6, 0.8, 7])
    assert row[16:20] == [0.1, 0.2, 0.3, 0.7]
    assert row[28:32] == [0, 1, 17, 0.8]
    assert row[219] == 300 and row[227] == 17
