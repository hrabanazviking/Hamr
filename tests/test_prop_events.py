"""Motion, authored cues and absolute sample ownership for finished Blender assets."""

from typing import Any

import pytest

from hamr.movie.props.timeline import Scene, compile_scene


def _payload() -> dict[str, Any]:
    return {
        "version": 1,
        "blend": "stage.blend",
        "frames": 120,
        "fps": 24,
        "rate": 48000,
        "width": 640,
        "height": 360,
        "entities": [
            {
                "id": "star",
                "kind": "object",
                "name": "Amber",
                "start": 12,
                "keys": [
                    {"frame": 0, "offset": [0, 0, 0]},
                    {"frame": 8, "offset": [0, 0, 1]},
                    {"frame": 12, "offset": [0, 0, 1]},
                    {"frame": 20, "offset": [0, 0, 0]},
                ],
                "markers": [{"frame": 20, "type": "contact", "name": "land"}],
                "cues": [
                    {
                        "id": "lift",
                        "when": {"type": "motion_start"},
                        "sound": "bell",
                        "gain_db": -6,
                    },
                    {"id": "rest", "when": {"type": "motion_stop"}, "sound": "tap"},
                    {"id": "touch", "when": {"type": "contact", "name": "land"}, "sound": "tap"},
                ],
            }
        ],
    }


def test_shift_one_entity_moves_its_poses_and_cues() -> None:
    """Retiming an object leaves the independent collection at its original clock."""
    data = _payload()
    data["entities"].append(
        {
            "id": "sky",
            "kind": "collection",
            "name": "Backdrop",
            "start": 5,
            "markers": [{"frame": 2, "type": "state", "name": "dawn"}],
            "cues": [
                {"id": "day", "when": {"type": "state", "name": "dawn"}, "sound": "bell"},
                {"id": "night", "when": {"type": "state", "name": "dusk"}, "sound": "bell"},
                {"id": "wrong", "when": {"type": "contact", "name": "dawn"}, "sound": "tap"},
                {"id": "still", "when": {"type": "motion_start"}, "sound": "tap"},
            ],
        }
    )
    for start in (12, 23):
        data["entities"][0]["start"] = start
        packet = compile_scene(Scene.model_validate(data))
        poses = {p["frame"]: p["offsets"] for p in packet["poses"]}
        assert poses[start + 2]["star"] == pytest.approx([0, 0, 5 / 32])
        assert poses[start + 10]["star"] == [0, 0, 1]
        assert poses[start + 20]["star"] == [0, 0, 0]
        assert poses[start + 2]["sky"] == [0, 0, 0]
        actual = sorted((e["sample"], e["entity"], e["cue"]) for e in packet["events"])
        assert actual == [
            (7 * 2000, "sky", "day"),
            (start * 2000, "star", "lift"),
            ((start + 8) * 2000, "star", "rest"),
            ((start + 12) * 2000, "star", "lift"),
            ((start + 20) * 2000, "star", "rest"),
            ((start + 20) * 2000, "star", "touch"),
        ]
        lift = next(e for e in packet["events"] if e["cue"] == "lift")
        assert (lift["sound"], lift["gain_db"]) == ("bell", -6)


def test_path_length_counts_turns_and_returns_but_not_holds() -> None:
    """Three one-metre legs, a turn without a pause, then a hold before backtracking."""
    data = _payload()
    entity = data["entities"][0]
    entity["keys"] = [
        {"frame": 0, "offset": [0, 0, 0]},
        {"frame": 8, "offset": [0.6, 0.8, 0]},
        {"frame": 16, "offset": [0.6, 0.8, 1]},
        {"frame": 20, "offset": [0.6, 0.8, 1]},
        {"frame": 28, "offset": [0.6, 0.8, 0]},
    ]
    del entity["markers"]
    entity["cues"] += [
        {"id": "step", "when": {"type": "distance", "meters": 0.5, "every": 1}, "sound": "tap"},
        # Smoothstep(5/16) = 475/2048, reached 2.5 frames into the eight-frame leg.
        {"id": "sub", "when": {"type": "distance", "meters": 475 / 2048}, "sound": "tap"},
        {"id": "edge", "when": {"type": "distance", "meters": 2}, "sound": "tap"},
        {"id": "far", "when": {"type": "distance", "meters": 4}, "sound": "tap"},
    ]
    events = compile_scene(Scene.model_validate(data))["events"]
    observed: dict[str, list[int]] = {}
    for e in sorted(events, key=lambda event: event["sample"]):
        observed.setdefault(e["cue"], []).append(e["sample"])
    assert observed == {
        "lift": [24000, 64000],
        "rest": [56000, 80000],
        "step": [32000, 48000, 72000],
        "sub": [29000],
        "edge": [56000],
    }


def test_cues_on_both_sides_of_fractional_cut() -> None:
    """Shifted samples belong to exactly one slice, even outside the marker's frame."""
    data = _payload()
    data["rate"] = 44100
    entity = data["entities"][0]
    entity["markers"][0]["frame"] = 1
    entity["cues"] = [
        {**entity["cues"][2], "id": name, "offset_samples": delta}
        for name, delta in (("early", -1), ("exact", 0), ("late", 1))
    ]
    scene = Scene.model_validate(data)
    full = compile_scene(scene)
    left = compile_scene(scene, start=0, count=13)
    right = compile_scene(scene, start=13)
    assert left["sample_start"] == 0
    assert left["sample_end"] == right["sample_start"] == 23887
    assert right["sample_end"] == 220500
    assert left["poses"] + right["poses"] == full["poses"]
    assert left["events"] + right["events"] == full["events"]
    assert [(e["sample"], e["frame"]) for e in left["events"]] == [(23886, 12)]
    assert sorted((e["sample"], e["frame"]) for e in right["events"]) == [(23887, 13), (23888, 13)]


@pytest.mark.parametrize("sample", [-1, 0, 239999, 240000])
def test_offset_never_clamped_to_scene(sample: int) -> None:
    """An onset can land at the first or last sample without clipping an invalid offset."""
    data = _payload()
    entity = data["entities"][0]
    contact = entity["cues"][2]
    entity["cues"] = [{**contact, "offset_samples": sample - (12 + 20) * 2000}]
    if sample in (0, 239999):
        events = compile_scene(Scene.model_validate(data))["events"]
        assert [(e["sample"], e["frame"]) for e in events] == [(sample, sample // 2000)]
    else:
        with pytest.raises(ValueError):
            compile_scene(Scene.model_validate(data))


@pytest.mark.parametrize(
    "section, change",
    [
        ("scene", {"frames": 119, "rate": 44100}),
        ("scene", {"fps": "24"}),
        ("entity", {"start": -1}),
        ("entity", {"start": True}),
        ("key", {"frame": 1}),
        ("key", {"offset": [1, 0, 0]}),
        ("marker", {"frame": 1.5}),
        ("cue", {"offset_samples": False}),
        ("cue", {"gain_db": -61}),
        ("cue", {"gain_db": 0.01}),
        ("cue", {"when": {"type": "distance", "meters": 0}}),
        ("cue", {"when": {"type": "distance", "meters": 1, "every": -1}}),
        ("cue", {"when": {"type": "contact"}}),
    ],
)
def test_invalid_authoring(section: str, change: dict[str, Any]) -> None:
    """Reject bad local times, malformed conditions and nonintegral scene ends."""
    data = _payload()
    entity = data["entities"][0]
    targets = {
        "scene": data,
        "entity": entity,
        "key": entity["keys"][0],
        "marker": entity["markers"][0],
        "cue": entity["cues"][0],
    }
    targets[section].update(change)
    with pytest.raises(ValueError):
        Scene.model_validate(data)


@pytest.mark.parametrize("group", ["entities", "cues"])
def test_duplicate_id(group: str) -> None:
    """A changed target or sound cannot disambiguate repeated IDs."""
    data = _payload()
    if group == "entities":
        data["entities"].append({**data["entities"][0], "name": "Other"})
    else:
        data["entities"][0]["cues"][1]["id"] = "lift"
    with pytest.raises(ValueError):
        Scene.model_validate(data)


def test_inverse_boundary_and_subsample_floor() -> None:
    """An exact fractional-frame hit owns its sample even after smoothstep inversion."""
    data = _payload()
    obj = data["entities"][0]
    obj["start"] = 0
    obj["cues"] = [
        {"id": name, "when": {"type": "distance", "meters": meters}, "sound": "tap"}
        for name, meters in (("before", 0.00264599), ("exact", 0.002646), ("after", 0.00264601))
    ]
    events = Scene.model_validate(data).events()
    assert {e["cue"]: e["sample"] for e in events} == {"before": 479, "exact": 480, "after": 480}


def test_repetition_must_advance_at_excluded_scene_end() -> None:
    data = _payload()
    obj = data["entities"][0]
    obj["keys"] = obj["keys"][:2]
    obj["keys"][1]["frame"] = data["frames"] - obj["start"]
    obj["cues"] = [
        {"id": "tiny", "when": {"type": "distance", "meters": 1, "every": 1e-25}, "sound": "tap"}
    ]
    with pytest.raises(ValueError, match="interval"):
        Scene.model_validate(data).events()
