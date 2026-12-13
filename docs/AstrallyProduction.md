# Astrally CG Production

Nocturne is an original 200 mm hinged jewelry casket. The local workflow builds a new Blender scene, reopens it, measures a deliberately misfitted lid and clasp, applies a bounded repair and renders comparable evidence. It retains the failed version. A separate finish pass changes the lacquer, nacre, textile and ground after a visual inspection. The production module uses the existing Hamr Blender runner, Movie JSON and SHA helpers, and Movie's decoded clip verifier.

## Run from this checkout

Use a fresh directory and an environment with the project's dependencies, Blender on PATH or `BLENDER_PATH`, FFmpeg with libx264 and ffprobe. Use the checked-out sources. No service, download or plugin installation is involved.

```sh
source .venv/bin/activate
job=output/astrally-production/my-study
python -m hamr.production init "$job"
python -m hamr.production run "$job" --one
python -m hamr.production status "$job"
python -m hamr.production run "$job"
```

Keep the SHA-256 printed by `init` outside the project. Read `brief.json`, then inspect `r01/views.png`, `r01/overlays.png` and their counterparts under `r02`. Use the unscaled masks when measuring. Omitting the first `run --one` lets a single `run` perform the baseline and repair automatically. Repeating it after convergence spends no additional render.

After an actual inspection, use the available finish treatment only if the observation supports it. The example below records the finding from this study.

```sh
python -m hamr.production polish "$job" --note 'At F60 the pearls merge into a uniform band. Separate their highlights and give the cloth and lacquer distinct surface texture.'
python -m hamr.production compare "$job" r01 r03 "$job/repair"
python -m hamr.production compare "$job" r02 r03 "$job/blind" --blind
python -m hamr.production finish "$job"
python -m hamr.production verify "$job"
```

`verify "$job" --pin "$retained_digest"` also validates the out-of-band reference digest. A successful integrity check means the recorded evidence agrees with the measurements. Read `technical`, `vetoes`, `status`, `likeness`, `art` and `motion` separately. The commands never publish.

## Read the evidence

| File | Use |
| --- | --- |
| `brief.json`, `brief.lock`, `plates/` | Original drafting dimensions, observations, six orthographic drawings, fit and holdout assignments, fixed cameras, image sizes, gate thresholds and explicitly excluded disciplines |
| `rNN/request.json` | Exact parameter edit, diagnosis, parent receipt and hashes of the model, studio and capture scripts |
| `rNN/scene.blend` | Editable model, physically based materials, six softboxes, draped ground, camera and keyframed hinge. Make a separate copy before editing. |
| `rNN/audit.json` | Saved-scene camera matrices, evaluated solids, topology and 60 pose samples |
| `rNN/views.png`, `rNN/overlays.png` | Six shaded stills and six registered structural comparisons. Coral indicates missing coverage, cyan excess, violet a different part ID and gold an agreed clasp. |
| `rNN/report.json`, `rNN.pin` | Per-feature results and the chained evidence inventory |
| `rNN-film/` | 1080-square closed and open stills, 60 numbered PNGs, silent 576-square H.264 motion proof, six decoded stills, contact sheet and measurements |
| `blind/pair-1.png`, `blind/pair-2.png` | Matched stills with shuffled labels. Keep the private mapping in `producer-key.json` away from reviewers. No votes are generated. |

The design is an independently specified analytic drawing of three solids, written before building the first recorded candidate. Positive Z is up, the front faces negative Y, one Blender unit is 100 mm and the camera scale is 250 mm across 320 pixels. The body extends to 80 mm, the lid to 104 mm, and the front circular boss is 27 mm across. The fixture deliberately starts with a 180 mm lid and 16.8 mm boss. The solver can scale incorrect radii using measured mesh widths and the specified dimensions. The front loss is a diagnostic weighted by outline, lid and boss (72%, 20%, 8%). Five holdout views can veto a change and never supply correction values. These are additional projections of the same design.

The three solids are rendered in an isolated emission pass. This isolates dimensions from relief and cloth. The shaded views include the whole scene. The independently drawn top and bottom disks simplify the projecting clasp. A narrow cyan strip can remain at the front edge. Always check the local masks. An aggregate contour alone can hide a serious feature error.

The 34 structural and photographic predicates include silhouette and part overlap, symmetric boundary distances, the clasp center, measured radii, manifold edges and winding, degenerate faces, exposure, rigid transform drift, lid travel and sampled clearance. No individual failure is offset by a better average. A new veto, a repeated failure set without improvement or the five-round cap stops automatic repair. A placement or holdout-only fault beyond the available controls requires a new diagnosis and a separate matched study. A changed builder interrupts the comparison. Use a fresh job after a source change. A job resumes between sealed revisions. Run only one writer per project.

The hinge opens from 0° to 96° with quintic easing. The clearance check measures the lowest evaluated lid shell vertex against the body rim plane. It does not certify every decorative contact or continuous collision. The velvet sweep is an authored surface with folds and a flat footprint. There is no fabric dynamics solver. The PBR materials approximate finish under AgX. The beauty stills provide visual evidence for color and fine detail. The drawing supplies no measured color target.

`finish` reopens the chosen file, renders 24 fps on four CPU threads and verifies the decoded frame clock, per-frame mean RGB error against PNGs, travel, largest jump and endpoint holds. `verify` decodes again and checks the retained key frames. H.264 compression can create unique hashes during a static hold. Frame counts alone do not establish actual motion.

## Review and scope

Follow the [local production skill](../.agents/skills/astrally-cg-production/SKILL.md) and [review card](../.agents/skills/astrally-cg-production/references/repair-review.md). The producer records visible defects and selects edits. For an independent review, use `python -m hamr.production review "$job" /path/to/assessment.json` only with a real reviewer’s findings. The reviewer supplies their name, the post-film `evidence` digest, distinct ordered `frames` including 1, 30 and 60, and `likeness`, `art` and `motion` objects. Each judgment contains `result` (`accept` or `revise`) and a specific `observation`. Any revision request blocks acceptance. Local names are attestations, without identity authentication. Checksums detect ordinary changes and stale reviews. Keep important pins separately.

Nocturne is the implemented asset adapter. The comparison, receipt, camera, contour and motion techniques are reusable. A new subject needs its own reference drawings or licensed captures, feature labels, applicable gates, measurements and editable controls. The fixture cannot reconstruct arbitrary photographs or judge a human face. Character and audio are explicitly N/A in this silent product study. No Metal execution, character generation, full physics, commercial quality certification or cross-platform bit identity is claimed.

## Recheck the local study

```sh
job=output/astrally-production/nocturne
python -m hamr.production verify "$job" --pin 3fe48cf6b83565bb9dc8a36146d9d7e7208e0231a7973462bc2abda2a1bc9701
HAMR_PRODUCTION_JOB="$job" python -m pytest -q tests/test_production_contours.py tests/test_production_records.py tests/test_production_loop.py tests/test_movie_media.py
```

The opt-in test reuses this three-revision local study, verifies the decoded proof and writes a temporary blind pair. Negative tests cover stale reviews, missing artifacts, swapped views, damaged contours, wrong dimensions, camera drift, underperforming repairs and frozen or discontinuous motion.

## Technique provenance

The supplied Astra report informed the workflow. All production scripts and geometry were authored locally. No upstream scripts, examples or data were installed or copied. The following references identify the techniques and their limits.

- [Blender Agent Studio evidence](https://github.com/ifBars/blender-agent-studio/blob/main/docs/plugin-quality-evidence.md) motivates matched views and keeping technical eligibility separate from blind preference. Its technical-pass lantern lost its visual vote 0–3. Those scores are external evidence.
- [cc-blender-skill](https://github.com/RobLe3/cc-blender-skill) informed contour registration, fit diagnosis and overlay checks. Its reported character and newer fitting limitations are relevant here.
- [Blender Skills](https://github.com/EL4CTEO/blender-skills), [Blender Character](https://github.com/JCaraballo113/agent-skills/tree/main/skills/blender-character) and the [Blender Studio pipeline](https://studio.blender.org/tools/pipeline-overview/introduction) informed headless authoring, programmatic rebuilding and task review.
- [Stylized character training](https://studio.blender.org/training/stylized-character-workflow/), [Hair Nodes](https://docs.blender.org/manual/en/latest/modeling/geometry_nodes/hair/index.html), [Rigging](https://studio.blender.org/tools/pipeline-overview/asset-creation/rigging), [Wing It](https://studio.blender.org/projects/wing-it/) and [realistic human research](https://studio.blender.org/training/realistic-human-research/) inform specialist craft guidance. They are outside the local casket test.
- [libigl](https://libigl.github.io/libigl/tutorial/), [GarmentCode](https://doi.org/10.1145/3618351) and [FashionCraft](https://github.com/opopina/fashioncraft) are geometry, pattern and cloth research leads. Hamr does not load them in this workflow.
