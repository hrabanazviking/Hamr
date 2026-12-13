# Layered portrait hair

Use the portrait base and the packaged example from the Hamr checkout.

```sh
.venv/bin/hamr build examples/moonrelay-flow.yaml --base portrait -f blend -o output/flow-demo
.venv/bin/hamr build examples/moonrelay-flow.yaml --base portrait -f vrm -o output/flow-demo
.venv/bin/hamr build examples/moonrelay-flow.yaml --base portrait -f glb -o output/flow-demo
```

For the newer woven crown, satin finish and opt-in lid controls, see [Camellia v2](CamelliaReview.md).

## Controls

The existing `classic` default and `swept` paths use the standard finish. Change these fields under `hair` in a portrait YAML to try the new treatment. The other builders don't generate these portrait locks.

| Field | Values | Effect |
| --- | --- | --- |
| `fringe` | `classic`, `swept`, `layered`, `woven` | Layered uses offset arcs, tapered inner folds, loose strands and unequal lengths at the temples. |
| `finish` | `standard` (default), `directional`, `satin` | Both enhanced finishes require layered or woven geometry. It reads UV tangents and the local section profile in the Blender material. |
| `bloom` | 0 to 1, default 0 | Positive values require the directional or satin finish. Try 0.14. Adds a masked hair reflection effect in Blender 5. Use 0 to skip the compositor. |
| `volume` | 0 to 1 | Scales the width of the shaped front and side locks. |
| `highlight_strength` | 0 to 1 | Scales the painted highlight and main reflection band. Direct lighting and the rim remain. |

To isolate shape, use `fringe: layered` with the default finish and bloom. Next try `finish: directional`, then add bloom. Keep camera, pose, seed, colour management and lighting fixed. For the same fibres as the example, retain its anime groom block. The preset uses a CPU device, 320 guides and a child strand target of 3,200. The existing controls for guide density, individual radii, flyaways, seed and clumping still feed the same groom generator.

## Editing and export

- In the saved Blender portrait, unhide **Swept locks** to edit the 30 sparse paths. They are construction curves. The mesh and the dense **Scalp** groom are separate baked objects. Editing these paths does not live-update either one. `hamr.scripts.swept.read_locks` reads back edited control polygons for a refit.
- The `Hair` mesh material reads `AlongLock` (U follows arc length, V wraps the cross section), `LockProfile` (width, taper and per-lock phase), `Comb` and `Paint`. The UV tangent follows the deformed geometry. The shader treats the key direction as an artistic constant. Adjust **Eye plus key** and **Side light** for a different studio orientation.
- **Projection scale** and **Orthographic** use simple scene drivers. The fine striations fade as the projected section narrows. The approximation assumes a horizontal field of view and square pixels. Inspect unusual camera fits or portrait aspect ratios manually. The broader clumps and curved glints remain visible. The separate **Hair fibres** material keeps its hair BSDF.
- With bloom enabled, the compositor uses two colour AOVs, **Lock light** and **Lock coverage**. A threshold isolates the strongest glints. The coverage mask clips the 4 and 16 pixel spreads back to the visible hair. Radius is in output pixels. This setup was exercised in Blender 5.3.1, Cycles CPU. It uses scene compositor effects when available, with a node group fallback for earlier Blender 5 versions.
- Portable VRM and GLB builds retain the rig, lower-resolution shaped mesh, painted values and a coloured highlight. Blender hair curves, editable paths, shader graph, distance filter and compositor stay in the Blender output. A portable viewer's treatment of vertex colours will affect the result.
- These paths follow the head. No simulated wind or secondary dynamics are enabled in the example.

## Verification

```sh
RUN_BLENDER=1 .venv/bin/python -m pytest -q tests/test_flow_portrait.py tests/test_swept_portrait.py
```

The integration test builds swept, layered, directional and directional with bloom through the CLI. It reopens each output, checks that guide positions change with shape and remain constant between finishes, rotates the head by 45 degrees and compares the evaluated UV tangents. It also checks mesh clearance at five blink weights, camera projection drivers and the opt-in compositor connections. The bloom case requires Blender 5. The local review package includes matched stills and a turn to assess the rendered appearance.
