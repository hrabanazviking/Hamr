"""Original shot directions. No model SDK, transport or price assumptions."""

from __future__ import annotations

from typing import Any

from .project import Blocking, Native, Project, Shot, fingerprint

SOURCES = {
    "atmospheric_space": {
        "basis": "inferred from public implementation",
        "url": "https://afterlight-piscine-des-ormes.openai.chatgpt.site/",
    },
    "reflective_environment": {
        "basis": "inferred from public implementation",
        "url": "https://guizang-isle.op7418.chatgpt.site/",
    },
    "continuous_scale_reveal": {
        "basis": "author disclosed a prompt, adapted here as an original direction",
        "url": "https://x.com/bai_kang14431/status/2131725052747931925",
    },
}


def compile_shot(project: Project, shot: Shot) -> dict[str, Any]:
    """Compile without opening any asset or starting a renderer."""
    r = shot.recipe
    window = project.window(shot)
    source = shot.source
    controls: dict[str, Any] = {
        "renderer": source.type,
        **project.video,
        "start": shot.start,
        "end": shot.end,
        "rate": project.rate,
        **window,
        "tracks": ["master", *sorted(project.stems)],
    }
    if isinstance(source, Blocking):
        controls.update(camera=source.camera, action=source.action, exposure_ev=shot.exposure)
        if shot.reveal:
            controls["pullback_midpoint"] = shot.reveal
    elif isinstance(source, Native):
        controls.update(source.model_dump(exclude={"type"}))
    else:
        controls["clip_sha256"] = source.clip.sha256

    review = ["Check identity and costume at both ends, inspect motion and the cut on the master."]
    lines = [project.character.canon, shot.direction]
    if isinstance(source, Native):
        lines = ["Environment cutaway. Keep the cast off screen.", shot.direction]
        review = ["Inspect the horizon, surface motion and sound across the cut."]
    cues: dict[str, Any] = {}
    if r:
        review.append(
            "Name the local frame and explain unintended synthetic motion. "
            + (
                "Preserve deliberate stylized holds."
                if r.style == "stylized"
                else "Check inertia, gravity, skin detail and practical light falloff."
            )
        )
        lines.extend(
            [
                f"Follow {r.subject}. {r.composition}",
                f"Begin on {r.camera_start}. Finish on {r.camera_end}.",
                f"{r.lighting} Keep {r.palette} at a fixed {r.exposure_ev:+g} EV.",
            ]
        )
        if r.name == "atmospheric_space":
            lines.extend(
                [
                    "Anchor scale to the height of a door or a step. Move the camera sparingly.",
                    "Link shafts, reflections and soft bounce to one visible source.",
                    "Separate large shapes and establish the horizon before adding texture."
                    if r.variant != "detail"
                    else "Keep the layout locked. Resolve seams and roughness in focus.",
                ]
            )
            if r.edge_optics:
                lines.append(
                    "Very slight chromatic separation at the outer edges only. Sharp center."
                )
            review.append("Check scale, shaft occlusion and constant exposure during the move.")
        elif r.name == "reflective_environment":
            lines.extend(
                [
                    "Separate foreground silhouettes, the middle distance and a quiet horizon.",
                    f"Reflect the sky in {r.surface}. Make a ripple spread only after contact.",
                    "Nearby leaves move first, far branches later. Hold the horizon steady.",
                ]
            )
            review.append("Watch contact, ripple travel, reflection direction and sound together.")
        else:
            lines.extend(
                [
                    "Start on an extreme close-up of microtexture in one unbroken pullback.",
                    f"At local frame {shot.reveal}, reveal that the opening image was reflected in "
                    f"{r.surface}. Preserve the same light and landmarks into the wide view.",
                ]
            )
            cues["reveal"] = {
                "frame": shot.reveal,
                "sample": project.sample(shot.start + shot.reveal) - window["start_sample"],
            }
            review.append(
                f"Check frames {shot.reveal - 1} through {shot.reveal + 1} for a hidden cut."
            )
        if r.face:
            lines.append(
                "Keep the hair silhouette and a directional highlight along the locks. "
                "Preserve tapered eyeliner, lid shading and distinct lashes through the blink."
            )
            review.append("Inspect the eyelid and lash line before, during and after the blink.")
        cues["sound"] = {
            "frame": r.sound_frame,
            "sample": project.sample(shot.start + r.sound_frame) - window["start_sample"],
            "direction": r.sound,
        }
        if r.subtitle:
            cues["subtitle"] = r.subtitle
    if isinstance(source, Blocking):
        lines.append(f"Use the {source.camera} camera move for the {source.action}.")
    elif isinstance(source, Native):
        lines.append(f"Use the {source.camera} view at {source.fov:g} degrees of vertical field.")
    lines.extend(
        [
            "Avoid flicker, geometry drift, changing proportions and costume substitutions.",
            f"Deliver {shot.end - shot.start} silent video frames at {project.fps} fps, "
            f"{project.width}x{project.height}. Keep the editable assets and cue sheet.",
        ]
    )
    return {
        "version": 1,
        "shot": shot.id,
        "recipe": r.name if r else None,
        "reference": SOURCES[r.name] if r else None,
        "observations": [entry.model_dump() for entry in r.evidence] if r else [],
        "canon": project.character.canon,
        "prompt": " ".join(lines),
        "cues": cues,
        "review": review,
        "controls": controls,
        "prompt_only": [
            "Narrative, composition, camera descriptions and surface appearance",
            "Lighting and color except Hamr exposure, cosmetics and lens effects",
            "Sound design and subtitles. The master stays unchanged.",
        ],
        "assets": {
            "spec": project.character.spec,
            "references": [a.model_dump() for a in project.character.references + shot.references],
        },
    }


def prompts(project: Project, shot_id: str | None) -> dict[str, Any]:
    results = [compile_shot(project, s) for s in project.shots if shot_id in (None, s.id)]
    if not results:
        raise ValueError(f"Unknown shot: {shot_id}")
    return {"version": 1, "title": project.title, "shots": results, "sha256": fingerprint(results)}
