"""Verify the portrait rehearsal contract without rendering or asserting visual quality."""

import json
import re

from hamr.movie.portrait_review import portrait_recipe


def test_recipe_is_a_fresh_json_brief_without_decisions() -> None:
    brief = portrait_recipe()
    encoded = json.dumps(brief, ensure_ascii=False, allow_nan=False)
    assert brief["version"] == 1 and brief["name"] == "portrait_motion"
    assert json.loads(encoded) == brief
    assert not {"observations", "decision", "score", "passed", "reviewer"}.intersection(brief)
    assert "unresolved" in brief["evidence"]
    brief["checks"].clear()
    brief["captures"][0]["yaw_degrees"] = -1
    brief["controls"].clear()
    assert json.dumps(portrait_recipe(), ensure_ascii=False, allow_nan=False) == encoded


def test_capture_matrix_requires_each_angle_in_each_hair_state() -> None:
    brief = portrait_recipe()
    captures = [c for c in brief["captures"] if c["check"] != "alternate"]
    expected = {
        "front_matte": (0, "untextured"),
        "quarter_matte": (45, "untextured"),
        "profile_matte": (90, "untextured"),
        "front_finish": (0, "finished"),
        "quarter_finish": (45, "finished"),
        "profile_finish": (90, "finished"),
    }
    assert len(captures) == len(expected)
    assert {c["check"]: (c["yaw_degrees"], c["hair"]) for c in captures} == expected
    for key, (angle, material) in expected.items():
        instruction = brief["checks"][key]
        assert f"{angle}°" in instruction and material in instruction
    assert set(brief["checks"]) - expected.keys() == {
        "makeup",
        "eye_contact",
        "outer_lashes",
        "blink_attachment",
        "follow_through",
        "final_framing",
        "alternate",
        "hair_silhouette",
        "directional_sheen",
        "turn",
    }


def test_motion_and_makeup_checks_are_independent() -> None:
    checks = portrait_recipe()["checks"]
    assert len(checks) == len(set(checks.values())) == 16
    assert all(re.fullmatch("[a-z][a-z_]*", key) for key in checks)
    assert all(isinstance(text, str) and text.strip() for text in checks.values())
    assert "eyeliner" in checks["makeup"] and "mascara" in checks["makeup"]
    assert "converge" in checks["eye_contact"]
    assert "outer lash clusters" in checks["outer_lashes"] and "tapered" in checks["outer_lashes"]
    blink = checks["blink_attachment"]
    assert "lid margin" in blink
    assert blink.index("closing") < blink.index("fully closed") < blink.index("reopening")
    motion = checks["follow_through"]
    assert "pinned" in motion and motion.index("lag") < motion.index("settle")
    assert "delivery resolution" in checks["final_framing"]


def test_matched_controls_and_moonrelay_limits_are_explicit() -> None:
    brief = portrait_recipe()
    controls = " ".join(brief["controls"])
    for item in ("camera", "lighting", "seed", "matte", "control footage", "matching frames"):
        assert item in controls
    rehearsal = " ".join(brief["rehearsal"])
    assert "final framing" in rehearsal and "native speed" in rehearsal
    assert "slow motion" in rehearsal
    limits = brief["reference_limits"]
    assert "standard shader" in limits["moonrelay"] and "untextured" in limits["moonrelay"]
    assert "follow the head" in limits["motion"] and "fine fibers" in limits["motion"]


def test_alternate_still_and_motion_evidence_have_distinct_roles() -> None:
    brief = portrait_recipe()
    captures = {item["check"]: item for item in brief["captures"]}
    assert len(captures) == len(brief["captures"]) == 7
    alternate = captures["alternate"]
    assert alternate["match"] == "quarter_finish"
    control = captures[alternate["match"]]
    assert alternate["yaw_degrees"] == control["yaw_degrees"]
    assert alternate["hair"] == control["hair"] == "finished"
    assert set(alternate["vary_one_of"]) == {"lighting", "scale"}
    checks = brief["checks"]
    assert "alternate still" in checks["alternate"]
    for key in ("hair_silhouette", "directional_sheen", "turn"):
        assert key not in captures
    assert "final framing" in checks["hair_silhouette"] and "moving" in checks["hair_silhouette"]
    assert (
        "final framing" in checks["directional_sheen"]
        and "over time" in checks["directional_sheen"]
    )
    assert "continuous clip range" in checks["turn"] and "return" in checks["turn"]


def test_identity_review_is_separate_from_artistic_approval() -> None:
    brief = portrait_recipe()
    identity = brief["identity_review"]
    for term in (
        "independent reviewer",
        "original scene",
        "rebuilt scene",
        "intended framing",
        "control stills",
        "candidate clip",
        "separate from artistic approval",
    ):
        assert term in identity
    illustrations = brief["reference_limits"]["illustrations"]
    assert "four illustrated group images" in illustrations
    assert "only as art-quality references" in illustrations
    assert "Do not copy" in illustrations and "numerical thresholds" in illustrations
