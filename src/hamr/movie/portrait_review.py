"""Capture directions for a portrait rehearsal. No media access or review decisions."""

from typing import Any


def portrait_recipe() -> dict[str, Any]:
    """Return a fresh, JSON-ready brief for a reviewer and the portrait artist."""
    views = {"front": 0, "quarter": 45, "profile": 90}
    materials = {"matte": "untextured", "finish": "finished"}
    return {
        "version": 1,
        "name": "portrait_motion",
        "captures": [
            {"check": f"{view}_{suffix}", "yaw_degrees": yaw, "hair": material}
            for suffix, material in materials.items()
            for view, yaw in views.items()
        ]
        + [
            {
                "check": "alternate",
                "yaw_degrees": views["quarter"],
                "hair": "finished",
                "match": "quarter_finish",
                "vary_one_of": ["lighting", "scale"],
            }
        ],
        "optional_nine_view": {
            "source": "https://github.com/icesixgod/awesome-astra-blender-characters/tree/"
            "2b54222f8d39db7ba7ae7444d6fec985be7ad5b1",
            "instructions": (
                "Select the additional policy by filling rebuild.nine_view. Measure azimuth "
                "from −Y through −X (90°, nose to image right). Use one saved scene, a locked "
                "orthographic camera scale, distance, target and square crop. At 90° elevation "
                "aim straight down, nose toward image bottom. Supply separate images, check "
                "each in its own right and retain the moving evidence."
            ),
            "nine_view": [
                {
                    "azimuth_degrees": yaw,
                    "elevation_degrees": elevation,
                    "scene_sha256": "",
                    "projection": "orthographic",
                    "ortho_scale": None,
                    "distance": None,
                    "target": [None, None, None],
                    "image": {"path": "", "sha256": "", "approved_by": ""},
                }
                for yaw, elevation in [*((n, 0) for n in range(0, 360, 45)), (0, 90)]
            ],
        },
        "identity_review": (
            "Require an independent reviewer to compare the original scene and rebuilt scene "
            "at the intended framing. Match each scene to the control stills and the exact "
            "candidate clip. Compare face proportions, eye shape, hairline and costume at "
            "corresponding poses. Record both scene revisions, control and clip hashes, "
            "frame ranges and any differences. Keep this finding separate from artistic approval."
        ),
        "controls": [
            "Use the portrait rig. Lock camera, lens, framing, lighting, exposure, color "
            "transform, resolution and seed. Turn the head to each yaw with eyes open.",
            "Keep geometry, groom and pose identical within each pair. Give only the hair "
            "a neutral matte material without textures, painted highlights or bloom. "
            "Restore the finished hair materials and effects for the second pass.",
            "For the alternate still, repeat the finished 45° pose with a second light setup "
            "or a different image scale. Log which setting changed and hold the others fixed.",
            "Compare control footage and candidate side by side at matching frames. "
            "Use the same animation, camera path, lights and frame rate. Label each take "
            "with its asset revision and clip hash. Repeat both takes for a new light setup.",
        ],
        "rehearsal": [
            "Let the hair settle. Hold eye contact with the lens, look at a second mark, "
            "then return to the lens.",
            "Capture both eyes at the front and at 45°. Record a complete blink from open "
            "through half closed, closed, half open and open again. Keep the intervening frames.",
            "Turn briskly toward profile, stop, hold for the tips to settle, then return. "
            "Include the shoulders and a rim light in a matched diagnostic take.",
            "Replay the finished shot at its final framing and native speed with the master. "
            "Then inspect slow motion and original-resolution crops beside the control.",
        ],
        "checks": {
            "front_matte": (
                "Front 0°, untextured. Trace the part and hairline into distinct locks. "
                "Check for a continuous helmet shape or exposed scalp gaps."
            ),
            "quarter_matte": (
                "At 45°, untextured, trace overlapping temple locks from root to tip. "
                "Check that the fringe clears the lashes and cheek."
            ),
            "profile_matte": (
                "Profile 90°, untextured. Follow the crown into the back volume. "
                "Look for flat spots, abrupt steps and blunt ends instead of tapered tips."
            ),
            "front_finish": (
                "Front 0°, finished. Compare with the matte view. Check that the hairline "
                "and smaller strands remain readable under the brightest glints."
            ),
            "quarter_finish": (
                "At 45°, finished, follow the highlight through the turn. Check that it "
                "follows the direction of each lock without swimming or jumping between locks."
            ),
            "profile_finish": (
                "Profile 90°, finished. Inspect backlit tips against the background. "
                "Look for halos, flickering edges and strands that disappear in bloom."
            ),
            "makeup": (
                "Trace the eyeliner into a clean tapered wing. Check that the crease shadow, "
                "mascara and liner stay distinct and move with the lid through expression changes."
            ),
            "eye_contact": (
                "Check both eyes converge on the intended target and regain eye contact. "
                "Track catchlights and lid coverage for jumps or a wandering pupil."
            ),
            "outer_lashes": (
                "Inspect the outer lash clusters from front and side. Follow each curved fan "
                "to tapered tips. Look for varied lengths and spacing without a solid black wedge."
            ),
            "blink_attachment": (
                "Step through closing, fully closed and reopening frames. Check that lash "
                "roots stay on the moving lid margin, lids meet and lashes clear the cornea."
            ),
            "follow_through": (
                "Track roots and tips separately during the turn and stop. Check that roots "
                "stay pinned while tips lag and settle without crossing the face or clothing."
            ),
            "final_framing": (
                "Watch motion at delivery resolution, framing and frame rate. Check that gaze, "
                "lash shape and hair silhouette read through the cut without shimmer or popping."
            ),
            "alternate": (
                "Compare the alternate still with the finished 45° control. Describe how the "
                "change in lighting or scale affects lock separation, liner and lash visibility."
            ),
            "hair_silhouette": (
                "At final framing, trace the moving outline of the fringe, crown and loose tips "
                "against the background. Mark frames where locks merge, pop or lose their shape."
            ),
            "directional_sheen": (
                "At final framing, track a band of sheen along one lock over time. Check that "
                "its direction follows the fibers as the head moves relative to the light. "
                "Flag fixed white streaks, crawling highlights or flashes."
            ),
            "turn": (
                "Cite a continuous clip range from the start of the head turn through the stop "
                "and return. Compare the moving face to the original and rebuilt scene controls "
                "at corresponding angles. Flag identity drift, abrupt jumps or hidden cuts."
            ),
        },
        "reference_limits": {
            "illustrations": (
                "Use the four illustrated group images only as art-quality references for "
                "shape, lighting and detail. Do not copy their assets or derive numerical "
                "thresholds from them."
            ),
            "moonrelay": (
                "Moonrelay Flow compares swept hair (A), layered hair with a standard shader "
                "(B) and the directional finish (C). Capture all three views again with "
                "untextured hair. Turning off bloom leaves the shader active."
            ),
            "motion": (
                "The Moonrelay turn and blink stills are comparison aids. The example locks "
                "follow the head. Verify independent tip motion and full blink attachment on "
                "the current take, including fine fibers outside the mesh clearance test."
            ),
        },
        "evidence": (
            "Record what you saw for each check, the take, the zero-based frame or half-open "
            "range [start, end), and the supporting view or clip. Separate suspected causes "
            "from observations. Leave missing or uninspected evidence unresolved."
        ),
    }
