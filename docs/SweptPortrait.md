# Swept portrait hair

From a Hamr checkout with its local environment installed, use a fresh output directory.

```sh
dest="$(mktemp -d)"
.venv/bin/hamr build examples/moonrelay.yaml --base portrait -f blend -o "$dest"
.venv/bin/hamr build examples/moonrelay.yaml --base portrait -f vrm -o "$dest"
.venv/bin/hamr verify-rig "$dest/tsubaki.vrm"
RUN_BLENDER=1 .venv/bin/python -m pytest tests/test_swept_portrait.py -q
```

Open `tsubaki.blend` in Blender and render the camera view. The example targets Cycles on CPU. The studio shader and guide curves are visible in a rendered view.

## Make a controlled comparison

Copy the example and change just `hair.fringe` from `swept` to `classic`. Build both into separate directories. Keep the camera, lighting, character, seed, and groom counts identical. Ordinary presets default to classic even when the hairstyle already says wavy.

| Control | Effect on the portrait base |
| --- | --- |
| `hair.fringe` | `swept` selects 27 overlapping tapered sections at the forehead and temples, clears space at the crown and moves the flower forward. |
| `hair.volume` | 0 through 1 scales the swept cross sections, leaving the paths in place. The example uses 0.68. |
| `hair.highlight_strength` | Both classic and swept fringes use this setting. Values from 0 to 1 control two bands of reflected light in Blender and a softer highlight painted on the portable mesh. Tsubaki defaults to 0.6. The swept example uses 0.72. |
| `hair.groom` | Optional hair curves. In the example 320 guides share a 3,200-strand scalp budget with 51 loose fibres. The guide radius goes from 55 to 5 micrometres. Seed 3217 fixes the sampling pattern. |

The root, mid and tip colours remain the palette. The **Hair** mesh material uses **Comb**, **HairFlow** and **Paint**. Edit **Silk band** for the main and secondary reflection, or the second input of **Highlight strength** to change their intensity. These nodes leave the separate fibre material intact.

## Edit and reuse

* Edit the **Scalp** hair curves to groom the interpolated strands. The **Flyaways** curves are separate. These objects follow the head bone.
* Enable the hidden **Swept locks** curve object in the Outliner for the 27 sparse paths. Each control point radius stores half-width in scene units. In Blender with Hamr on the import path, `hamr.scripts.swept.read_locks(bpy.data.curves["Swept locks"])` returns normalized paths and cross-section profiles for fitting another head. The mesh and dense curves are baked independently. To regenerate the source portrait after a design change, edit the paths in `src/hamr/scripts/swept.py` and rebuild.
* For a lightweight mesh omit `hair.groom` or use the realtime preset. VRM and GLB retain the shaped hair mesh, vertex colours and rig. Blender hair curves, control polygons, interpolation nodes and the Cycles shader stay in the studio file.
* The style applies to `--base portrait`. Existing scripts can continue using the classic hair and material helpers with no new arguments.
