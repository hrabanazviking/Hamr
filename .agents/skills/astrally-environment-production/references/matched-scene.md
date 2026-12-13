# Matched-state review

Choose a pair: damage before/after, dry/wet, present/future, first pass/repaired, or comparable variants of a scene. For lighting-only work, use a whole-location invariant that includes the structural surfaces you must not alter. For a variant with partial collapse, protect unaffected load-bearing anchors, walk surface and camera path; explicitly identify the subset that should change. Sample the opening, middle, transition and end; whole-shot continuity requires separate complete-frame review.

## Blender camera/layout evidence

Produce an audit of each saved scene, not an assertion from the scene generator. The script evaluates the active camera per frame, including camera switches, and records its world matrix, actual projection matrix, image gate and display settings. Protected objects must be named evaluated meshes; it hashes their evaluated local vertices, edges and face membership and records their world transforms. Reflection, visibility, material, lighting, screen masks, unrelated geometry, and collision are not certified by this test. The script does not modify a .blend.

From the project root:

```sh
audit=.agents/skills/astrally-environment-production/scripts/audit_pair.py
blender --background baseline.blend --disable-autoexec --python-exit-code 2 --python "$audit" -- capture --frames 1,24,48 --anchor Platform --anchor Pier_A > baseline-capture.log
blender --background revised.blend --disable-autoexec --python-exit-code 2 --python "$audit" -- capture --frames 1,24,48 --anchor Platform --anchor Pier_A > revised-capture.log
python3 "$audit" compare baseline-capture.log revised-capture.log
```

Run with actual fixed-capture cameras enabled. Use new log files; stdout includes Blender's normal process banner and exactly one `ASTRALLY_CAPTURE` record. Exit 0 means the sampled protected invariants matched; 1 = mismatch; 2 = invalid/missing data or refused input. Do not widen tolerances to obtain a pass.

For browser/native scenes, export equivalent fixed view/projection matrices and measure landmark transforms from the runtime after loading. This Blender helper does not read Three.js cameras.

## Visual/temporal acceptance

- **Clay frames:** compare architectural outline, framing and depth separation without material, grading or fog covering defects. Reopen the delivered scene and capture the same path.
- **Beauty frames:** compare intended appearance at the same positions in the walk. Review readable silhouettes and signs, key/bounce coherence, ground contact, reflection alignment, fog and texture scale. Capture a controllable reflection A/B when reflections are a creative target; watch transitions for temporal popping, clipping, repeated texture bands and depth flicker.
- **Path/transition:** test controls through the actual entry point. Confirm perspective and travel continuity by monitoring pose and collision at representative crossings. Ordinary state switches must not jump the viewer or reset motion; if a cut is intentional, record that difference.
- **Color:** compare scene-linear diagnostic passes where available and review the actual display-transformed beauty shot; separate choices of exposure, hue and contrast. Pairwise comparison does not establish likeness to an original reference that has a different lens or light.
- **Negative controls:** introduce a camera drift, swapped/altered structural mesh, or a visual defect in a disposable candidate to prove the relevant gate can detect it. Keep the source and original artifacts intact.

## Provenance

[norio/tokyo-platform: scene structure](https://github.com/norio/tokyo-platform/blob/main/src/model.ts), [lighting](https://github.com/norio/tokyo-platform/blob/main/src/illumination.ts), [optics](https://github.com/norio/tokyo-platform/blob/main/src/optics.ts), [asset credits](https://github.com/norio/tokyo-platform/blob/main/CREDITS.md): one station topology under changed dressing, purposeful local optics and attributed material inputs. No external code, textures or model assets imported into this skill. [Blender Studio pipeline](https://studio.blender.org/tools/pipeline-overview/introduction): separate production stages and review. [Blender Agent Studio's paired evaluations](https://github.com/ifBars/blender-agent-studio/blob/main/docs/plugin-quality-evidence.md): visual preference must remain distinct from technical approval.

## Tool smoke test

`BLENDER=/opt/homebrew/bin/blender sh .agents/skills/astrally-environment-production/scripts/smoke_test.sh` builds disposable test scenes, never a production sample. Verified on Blender 5.3.1 and Apple Python 3.9.6: material-only variant accepted; changed camera position, lens, and protected mesh rejected; missing capture and missing anchor refused.
