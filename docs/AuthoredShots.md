# Authored character and object shots

Use `astrally direct render` to turn local, independently authored 3D data into numbered PNGs and a silent H.264 shot. The Mac needs direct access to Metal. Native drawing needs Apple clang with C++20, Foundation and Metal. The Blender worker needs Blender with a working Cycles Metal device. Both use FFmpeg with libx264 and ffprobe. The renderer selection is explicit. A failed job leaves evidence in its own directory and stops. Use a new path to retry.

## Prepare the source

For native Metal, supply one opaque triangle asset or an ordered list with one asset per output frame. For Blender, supply a trusted, self-contained scene with a static active camera. Use an orthographic camera for nonzero yaw. Pack images first and remove external dependencies. Linked libraries, missing image packing, camera parents, constraints, animated camera objects, border renders, multi-view, sequencer strips and compositor graphs are unsupported. Auto-execution is disabled. Only use scenes of known origin. This worker cannot audit all possible cache, driver and plug-in dependencies.

The recipe pins a reference file which is hashed for comparison. It never becomes a shader input. Put the recipe next to its assets, use relative paths with no parent segments, and take a SHA-256 of each input after editing. Use `astrally direct render-schema` to inspect the complete JSON contract. For example, this script creates a native recipe in a folder containing the artwork and a finished mesh.

```python
import hashlib, json, math
from pathlib import Path

def pin(name):
    return {"file": name, "sha256": hashlib.sha256(Path(name).read_bytes()).hexdigest()}

recipe = {
    "version": "astrally.render/1", "backend": "metal", "reference": pin("target.png"),
    "origin": "Studio sculpt, pose 1", "direction": "Upper-left key, compare first view",
    "source": {"kind": "astrmesh/1", "poses": [pin("actor.astrmesh")],
               "center": [0, 0, 0], "height_units": 2.4, "depth_units": 8},
    "width": 720, "height": 1080, "fps": 12, "pivot": [0, 0, 0],
    "yaw": [10 - 10 * math.cos(i * math.pi / 23) for i in range(24)]
}
with open("metal.json", "x") as f:
    json.dump(recipe, f, indent=2)
```

For the Blender version keep the reference, direction, resolution, fps and angles. Set `backend` to `blender`, set `origin` to the actual source and replace `source` with `{"kind":"blend","scene":pin("actor.blend"),"first_frame":1,"samples":16,"denoise":False}` in the script. Set `pivot` in Blender world coordinates. The scene camera controls framing. Motion uses successive scene frames with an additional camera orbit around the initial camera up axis. Check the displayed pose and lighting yourself. Matching the metadata alone cannot prove registration or independent authorship.

```sh
astrally direct render metal.json take-a --backend metal
astrally direct render blender.json take-b --backend blender
astrally direct check-render take-a
astrally direct check-render take-b
astrally direct compare-renders take-a take-b review-a
```

Either recipe can run alone. An omitted backend defaults to Blender unless supplied by flag. A conflicting flag fails. The existing avatar, shot comparison and audio-first movie commands retain their previous defaults. Native rendering does not invoke Blender. It draws triangles with the packaged Metal shader, a depth buffer and 4× MSAA. Shader compilation, PNG readback and H.264 encoding are local host tasks. The Blender worker requires Cycles Metal and optionally runs CPU denoising. No CPU render fallback is accepted.

## Author an opaque Metal mesh

Use `hamr.direct.astrmesh.write_pose(path, positions, triangles, normals, colors)` with a new `Path` ending in `.astrmesh`. It returns the asset SHA-256. World coordinates run right, down and toward the viewer in the rest view. The vertical span is `height_units`. The orthographic depth range is centered on `center[2]` and spans `depth_units`. Yaw is in degrees about the supplied pivot. A positive yaw moves a point in front of the pivot rightward. The shader has a fixed upper-left key, a muted plum clear color and two-sided shading. Bake local color variation into corner RGB when authoring. There is no texture projection, transparency, skeletal evaluator, hair simulation, arbitrary shader loading, global illumination or native shadow mapping.

An independent C++ writer can emit the following tightly packed little-endian data.

| Block | Layout |
| --- | --- |
| Header | Seven ASCII bytes `ASTRM01` and one NUL byte, then two uint32 counts N and T |
| Positions | N × 3 float32 XYZ coordinates |
| Faces | T × 4 uint32 entries, three zero-based indices then a material role |
| Corner normals | T × 3 × 4 float32, unit XYZ with fourth component 1 |
| Corner colors | T × 3 × 4 float32, sRGB in [0,1] with alpha 1 |

For the Python writer omit the fourth normal and color components. Roles 0, 11, 12 and 14–17 shade matte surfaces. 1 and 2 shade skin, 8 and 9 shade hair, 13 shades polished trim. 3–7, 10 and 18 are graphic color layers. The packet supports 2.5 million vertices and 1.5 million triangles per pose. Expanded input across the sequence is limited to 1 GiB. Each dimension must be even and 64–2048 pixels. Use 1–48 frames with up to 48 million pixels total, at 1–60 fps. Longer work requires separate shots.

## Review and delivery

Read `job.json`, device `proof.json`, `receipt.json` and the decoded `movie.mp4`. Frame evidence lives under `metal/` or `blender/`. Keep the pinned recipe and inputs available at their original paths. Verification recomputes the recorded source and output hashes, checks the renderer evidence and decodes every movie timestamp. Keep the receipt digest separately for provenance. This local bookkeeping is not authentication.

For two independent takes, inspect the exact reference, the contact sheet, **all** frames and the crops that establish the character's identity. The sheet uses Metal left and Blender right. Record quality, reference and motion separately in a copy of `review-template.json`. In this shared review schema `cycles` names the Blender worker. Select only after both takes have been assessed and the chosen take passes all three checks. Use `revise`, `hold` or `abstain` with a null winner whenever the evidence is weak. Keep timing outside the choice.

```sh
astrally direct compare-renders take-a take-b review-a --assessment assessment.json
```

This records an artistic decision on finished shots. Neither verification nor selection grants release. For a longer [audio-first edit](MovieWorkflow.md), an approved silent clip can enter through the existing `import` source with the correct digest, origin, timing and explicit reviewer. Keep the master audio, rehearsal and release review separate. The [geometry transport test](CharacterComparison.md) and the [lake pairing workflow](DirectRendering.md) serve different purposes.
