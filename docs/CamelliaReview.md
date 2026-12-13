# Camellia v2 portrait review

Use the versioned [portrait preset](../examples/camellia-v2.yaml) in this checkout. The controls extend the existing portrait base. The face mesh, iris shape and colour, existing front locks, red flower and gold details stay attached to the original rig.

```sh
.venv/bin/hamr build examples/camellia-v2.yaml --base portrait -f blend -o output/camellia-check
blender -b --factory-startup --disable-autoexec -t 2 --python-exit-code 1 \
  output/camellia-check/tsubaki.blend -P tools/portrait_orbit.py -- output/camellia-check/orbit 444 5
```

Use a fresh folder for each render. The orbit tool reads the saved portrait and makes temporary review changes in the background session. It refuses to overwrite an existing frame. For local fixes, append specific view names after the sample count, for example `az090 az135 roots`. Render the complete set after accepting the change.

## Portrait controls

| Field | Settings |
| --- | --- |
| `hair.fringe` | `woven` preserves the 30 layered controls and adds three crossing locks over the cap. A recessed clasp seats the flower. Other choices are `classic`, `swept` and `layered`. |
| `hair.finish` | `satin` varies painted bands by clump depth and offsets the reflection by lock phase. Both `satin` and `directional` require `woven` or `layered`. The default is `standard`. |
| `face.eyes.lashes` | `fans` grows 13 upper and six shorter lower tapers per eye from the posed liner. It also increases liner thickness near the outer corner. The default is `standard`. |
| `face.eyes.makeup` | `rose` fits an upper fold, corner shadow, interrupted lower accents, warm cheek wash and small highlights to the underlying face and eyelid geometry. The default is `standard`. |

The lighting effect uses the existing [flow shader controls](FlowPortrait.md). The Blender scene retains hair curves, construction paths and bloom. The rigged portable mesh exports keep shaped locks, eye geometry and vertex colours. Test the exact export preset when modifying these paths because the example is near the portrait triangle budget. The new controls do not add animated wind.

## View conventions and scope

The head faces −Y with +Z up. Front, 45, 90, 135, 180, 225, 270 and 315 degrees use the same orthographic height, scale, target and lighting. The nose points screen right at 90 degrees. The ninth camera points straight down along −Z with the face toward the bottom of the frame. All nine use the same scale. The crop covers the head and shoulders. The side views leave the lower ponytail outside the crop. Additional close views show the roots, temple, eyes, tie and wireframe. Three grey views isolate the evaluated face without hair. They retain small attached eye and mouth surfaces. They are diagnostics, not a new actor.

Review the actual saved file again after each change. Compare the orbital renders, then test blink and movement in an animated shot. Record observed shape, file integrity and motion quality separately. The mesh-only collision check does not cover individual fibre curves, clothes, arbitrary eye sizes or other poses.

## Upstream workflow

The project-local [blender-character-workflow](../.agents/skills/blender-character-workflow/SKILL.md) is from [icesixgod/awesome-astra-blender-characters](https://github.com/icesixgod/awesome-astra-blender-characters/tree/2b54222f8d39db7ba7ae7444d6fec985be7ad5b1/skills/blender-character-workflow). The [provenance record](../.agents/skills/blender-character-workflow/UPSTREAM.md) lists the pinned commit and all six exact Git blobs. The MIT license is retained. No upstream script or installer is part of the local skill. The review tool and Hamr generator changes were implemented here. The original artwork remains the style and identity reference. The back and top are authored interpretations.

```sh
RUN_BLENDER=1 .venv/bin/python -m pytest -q tests/test_camellia_v2.py tests/test_flow_portrait.py tests/test_swept_portrait.py tests/test_portrait.py
```
