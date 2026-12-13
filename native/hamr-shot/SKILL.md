---
name: hamr-shot
description: Render and check Hamr's native lake cutaway, compare a lighting change at a fixed camera and test apparent depth from a translated view. Use for CPU environment shots and shared lighting or wind changes.
---

# Hamr environment shot

Work from the Hamr checkout. Use [NativeShot](../../docs/NativeShot.md) for the
build, parameter limits, timing and encoding commands. Choose a fresh take folder.
Keep original plates and already rendered film files intact.

1. **Lock the shot.** Record frame range, dimensions, frame rate, lens, camera,
   seed and executable digest. Use the default to reproduce the original lake.
   Select `--scenario lake-v2` for coupled light and wind. Its accelerated sunset
   is a test cue. Use `--sun-rate 0` for a stable light direction.
2. **Match first, then change the view.** Run `review.py --out NEW_DIRECTORY`
   with the project Python. Read the strip left to right as original, new light
   at matching camera, translated view at fixed world state. Compare horizon,
   post contact, disc, glint and reed silhouettes. Read the signed bank and
   gate displacements in `comparison.json`. A color difference is not a score.
   The distant gate has planar relief. A single view cannot establish hidden
   geometry. Record what additional observation could disprove the layout.
3. **Isolate causes.** Request `--trace jsonl` on a locked V2 camera.
   Zero sun rate freezes light and shadow geometry. A moving reflection may
   still follow waves. Zero wind rate freezes the sampled slopes and reed pose
   while light can change their colors. Zero wind strength instead makes the
   water flat. If a control breaks, trace the corresponding state in
   [scenario.hpp](scenario.hpp) before adjusting downstream colors.
4. **Check the cut.** Render a short sequence, then repeat a nonzero subrange
   in a different folder. Compare PPM bytes and trace rows at absolute indices.
   Check frame cadence and motion after decoding with `hamr.movie.media`.
   Review the frames around ridge occlusion for sudden brightness changes.
   Record the tested ranges and remaining visual defects. Keep formal movie
   approval separate from this diagnostic.
