---
name: astrally-cg-production
description: Direct Astra-led 3D production in Astrally. Use to turn reference images or an art brief into editable assets and moving scenes, diagnose visual mismatches, drive local render-and-repair loops, and verify scene, character or object quality without delegating generation to another model.
---

# Astra CG production

Start from the requested deliverable, approved references, intended display size and motion. Preserve earlier work. Record the input hashes, required checks and budget before changing the asset. Keep working autonomously through measurable repairs within that budget.

## Route to the requested production, not the benchmark

Astra authors, renders, inspects and revises the requested work directly; Blender/Hamr are local production tools. Fix the chosen target instead of substituting a new unrelated demo. Only run a benchmark when the task is evaluating the system or when an isolated regression would answer a specific question.

- **Environment / scene:** use [environment production](../astrally-environment-production/SKILL.md) for editable set structure, layered lighting/materials/optics and matched camera/geometry checks. Its audit is not an aesthetic gate.
- **Human body or repeated cast member** — use [versioned body masters](../../../docs/BodyMasters.md) before fitting the face, hair or wardrobe. Inspect the registered anatomy, rights, rig and pinned revision. Author a bounded fit, verify the reopened scene and sample unilateral motion against fixed landmarks. Use separate fitting channels for the outfit. Keep the original when a local gate regresses.
- **Anime face proportions and textile close-ups** — use [face traces and textile detail](../../../docs/PortraitTextiles.md) after camera and body registration. Compare the intended nose silhouette, shading and jaw angles before accepting makeup. Generate selected trim fibres only on supported attachments, compare both detail levels and keep unresolved views open.
- **Character:** use [portrait layers](../../../docs/PortraitLayers.md) for the actual lid/iris/lash/lock controls, direct curve or mesh corrections and per-feature tests. A named character experiment is not the default generator.
- **Costume, clothing, shoes, gloves, jewelry, trim and nonfunctional decorative equipment** use [reference costume production](../astrally-reference-costume/SKILL.md). Start with `astrally costume validate brief.json` and `astrally costume plan brief.json`. The plan assigns applicable part IDs to ordered craft instructions and dependencies. For a raised or pinched shoulder, register each visible shoulder arc on its own owner, compare a skin-only pass with the dressed silhouette, and check arm elevation. For openings, separate sleeves, overlapping collars and cutouts, lock [the physical sections](../astrally-reference-costume/references/costume-structure.md) and review neutral geometry before shading. Have Astra author the requested editable asset, capture a fit revision, diagnose each part, then perform a locked audit and independently reviewed verification. Route mixed requests through both portrait and costume work. Keep the original body, bind a dedicated proxy to its rig and use matched poses.
- **Other mechanical assets** select the subject's own producer. Review construction, material, contacts and motion. Report any missing capability explicitly.

For a new subject, freeze a brief with reference provenance, camera/view roles (fit, held-out, diagnostic), feature-specific positive and negative criteria and protected regions. Save the first editable scene and its render. On each iteration, measure and visually inspect each failing region, choose an edit to the cause, then make a new saved revision and rerender a matched view and an unfit/stress view. Retain earlier successful features. A prettier average must not override a local quality veto. If successive edits do not alter the observed defect, change the underlying construction or check registration rather than repeating the adjustment. Separate technical, likeness, motion and aesthetic judgments; require evidence and leave untested axes explicitly open.

## Execute the casket benchmark when relevant

The local `hamr.production` fixture builds **Nocturne**, an original deep teal jewelry casket with a hinged lid and pearls. From the checkout use `source .venv/bin/activate`, then confirm the available commands with `--help`. Choose a fresh directory for a new brief. For an existing job, inspect `status` first and verify any existing evidence before resuming.

```sh
python -m hamr.production --help
job=output/nocturne-study-01
python -m hamr.production init "$job"
```

If initialization fails, diagnose it before continuing. Keep the returned `reference` digest outside the job. Check `brief.json` against the request. Use `python -m hamr.production run "$job" --one` for a single inspection round or the following commands for the bounded loop.

```sh
python -m hamr.production run "$job"
python -m hamr.production status "$job"
python -m hamr.production verify "$job"
```

Use `python -m hamr.production verify "$job" --pin "$reference"` with the separately retained reference hash when available. Keep the `run` result as well as `status`. The run result can request manual diagnosis even if the stored state says `repair`.

Nocturne cannot fit an arbitrary photograph, certify a character or simulate a garment. The commands below apply only to this benchmark.

## Inspect, repair and hand off

1. [Register the references](references/registration.md). Read `brief.json` and check the fixed cameras, measured dimensions, fit view and holdouts. Never use the candidate as its own target.
2. [Inspect geometry and motion](references/geometry-motion.md). Examine each relevant revision’s `scene.blend`, `views.png`, `overlays.png` and `report.json` in `r01/`, `r02/` and subsequent directories without saving over them. Match every defect to a view or frame and the saved asset.
3. [Compare and repair](references/repair-review.md). Let `run` perform its bounded iterations. At a blocker, diagnose the actual failed check and protect prior passes. Preserve the best revision and unresolved defects when the budget ends. For a fitted draft, inspect the finish and decide whether the optional atelier pass is warranted.
4. When status is `awaiting_motion_proof`, run `python -m hamr.production finish "$job"` for the motion proof in `rNN-film/`. [Check materials, optics and timing](references/light-and-motion.md) on the selected revision and decoded movie.
5. Report integrity, technical results, likeness, motion and art direction separately. When `awaiting_independent_review`, set `review_file` to the independent reviewer’s JSON file and submit it with `python -m hamr.production review "$job" "$review_file"`. Keep required human decisions pending until received. Recheck `status` and `verify` after each handoff. A nonzero verification result means the evidence needs investigation. Integrity checks alone cannot grant artistic approval.

Return the selected revision, paths to editable and rendered evidence, measured improvements, remaining gates, N/A reasons and the next concrete repair if blocked. The proof stays local. No publication is implied.
