# Hamr movie workflow

An [authored shot](AuthoredShots.md) can be produced with `astrally direct render` using native Metal or Blender before editorial import. Verify its silent H.264 movie, match the project clock and use the existing `import` source once approved. The `native` type below remains the C++ lake worker.

Start with a finished PCM master. Plan cuts in frames, give each shot a source and direction, then approve the exact takes that belong in the cut. Run from the checkout with its Python environment active. The existing avatar CLI stays separate.

```sh
source .venv/bin/activate
python -m hamr.movie --help
python -m hamr.movie prompt examples/tidegate.movie.json --shot reveal
```

The last command reads just the JSON. It returns the prompt, separate sound and subtitle cues, applied controls, reviewer checklist, reference attribution and a deterministic digest. It needs no footage or renderer. All commands are local. There is no provider SDK, network submission, credential lookup or paid generation in this module.

## Render a two-second test

Use a fresh directory for each demo. The `demo` command copies the project and Hamr character YAML and writes an original four-note score and two stems. Use Blender on the shell path or Hamr's `BLENDER_PATH`. FFmpeg with libx264 and ffprobe must be on the shell path.

```sh
python -m hamr.movie demo examples/lantern-cue.movie.json output/first-cut --character examples/tsubaki.yaml
P=output/first-cut/movie.json
python -m hamr.movie plan "$P"
python -m hamr.movie render "$P"
```

[Lantern Cue](../examples/lantern-cue.movie.json) makes an orbiting wave and a closer nod. [Tidegate](../examples/tidegate.movie.json) combines three original shot recipes with the native C++ lake renderer. Use a C++17 toolchain and the checkout's Makefile for the latter.

```sh
make -C native/hamr-shot
python -m hamr.movie demo examples/tidegate.movie.json output/ferry --character examples/tsubaki.yaml
P=output/ferry/movie.json
python -m hamr.movie prompt "$P"
python -m hamr.movie plan "$P"
python -m hamr.movie render "$P"
```

The first render builds one reusable, editable `.blend` with Hamr's builtin clothed rig. Blender applies staging, camera, joints and face keys at render time. This uses the starter's limited appearance controls. Editing the cached rig breaks its checksum. Keep hand edits in a separate copy and import the resulting clip. Native shots render to private numbered PPM files, which are checked, encoded and discarded. No Blender installation is required for an import-only or native-only project.

## Review before assembly

Give a separate reviewer the clip, the request JSON under the reported workspace, and its master and stem WAV windows. The clips are intentionally silent. Inspect the entire motion, edges of the cut, and the relevant frame on the master. For each shot use the exact `candidate` displayed by `plan`, the reviewer's name, their actual findings and a zero-based frame within the shot. The following is a command template. Set the shell variables from that review.

```sh
python -m hamr.movie review "$P" "$SHOT" accept --candidate "$TOKEN" --by "$REVIEWER" --frame "$FRAME" --note "$FINDING"
python -m hamr.movie handoff "$P" "$SHOT"
```

Use `reject` in place of `accept` for a failed take. A rejection can withdraw an acceptance and excludes the same decoded frame sequence even if renamed. Edit the source, camera or performance and run `python -m hamr.movie render "$P" --shot "$SHOT"`. A revised brief using the same pixels needs fresh review. The original review remains on file. The CLI rejects the producer's own reviewer label. This is an honor system for collaborators with filesystem access. It does not authenticate people.

The default `technical` profile is for engineering checks and blocking. After **every** current take has been accepted, run

```sh
python -m hamr.movie assemble "$P"
python -m hamr.movie verify "$P"
```

Both commands return a path, file SHA-256, ordered candidate tokens and a decoded proof. Assembly uses lossless intra H.264 in MOV with the original 16-bit PCM audio. Verification checks all presentation timestamps and durations, decoded frame hashes in order, channels, sample count and PCM hash. Export is refused on missing, changed, pending, rejected or failed takes. A verified cached cut is reused. An older export stays in history, so always get the current path from `verify`.

For players that lack the lossless High 4:4:4 Intra profile, set `CUT` to that path and make a separate viewing copy. This compresses picture and copies the audio stream intact.

```sh
ffmpeg -nostdin -v error -xerror -n -i "$CUT" -map 0:v -map 0:a -c:v libx264 -profile:v high -pix_fmt yuv420p -crf 15 -threads:v 1 -movflags +faststart -c:a copy preview.mov
```

## Rehearse and release

Set the top-level `"profile": "release"` on a working copy of the project. Pick the review requirements before accepting the shots. The profile alone preserves existing takes. A revised direction, control image or source scene changes that shot's candidate token. Only a change to render inputs or the renderer requires new pixels.

```sh
python -m hamr.movie rehearse "$P" > screening.json
CUT=$(python -c 'import json; print(json.load(open("screening.json"))["cut"]["path"])')
python -m hamr.movie diagnose "$CUT"
python -m hamr.movie checklist portrait_motion > portrait-capture.json
```

A rehearsal requires accepted takes and produces a verified MOV under `rehearsals/`. Its version 1 form starts at `NOT_REVIEWED`. Copy the file named by `template` to a new file outside the workspace.

```sh
python - <<'PY'
import json
from pathlib import Path

template = Path(json.loads(Path("screening.json").read_text())["template"])
with Path("review.json").open("xb") as copy:
    copy.write(template.read_bytes())
PY
```

1. A reviewer independent of the producer watches the entire rehearsal at delivery speed with its master mix, inspects transitions, then steps through suspect ranges. Read the per-shot `instructions` and the indicated request packets. Record the reviewer, `reviewed_video` and `reviewed_audio`. Keep the screening, cut digest, shot order, candidate tokens and shot boundaries intact.
2. Enter one concrete observation for each required `check`. Narrow each range to a witnessed interval. Use **absolute zero-based project frames**, with an exclusive end, even for the point in the shot compared to a still. The form binds each observation to the appropriate clip, WAV slice, still or screening digest. Keep `observed` for regular evidence.
3. Inspect every flagged interval. Use `cleared` with the reason a suspected problem was ruled out or `intentional` with the reason it serves the declared brief. To declare intent, add a shot field such as `"intentional_exceptions": {"freeze":"Hold the last pose until the bell", "silence":"Pause before the downbeat"}`. The third supported key is `black`. A fully static take requires declared intent. A listening exception requires all-zero PCM throughout the shot, declared silence and a separate `silence_justification`. Picture playback and a complete master audio track are always required.
4. List missing requirements and findings honestly. An open P0 or P1 blocks release. For example, an entry in the portrait shot's `findings` could read as follows.

```json
{
  "severity": "P1", "status": "open", "evidence": "blink_attachment",
  "observation": "The outer lash floats above the closing right lid.",
  "cause_hypothesis": "The lash may be following a different eyelid weight.",
  "fix": "Check the root binding during closure.",
  "verification": "Inspect the closing and opening frames again at the delivery crop."
}
```

The `evidence` value links to a timed observation on that shot. Keep a suspected cause separate from the observation. Choose `REJECT` for a failed review. Use `APPROVE` only with complete evidence, no unreviewed requirements and no open severe findings. Submit either decision with

```sh
python -m hamr.movie assemble "$P" --review review.json
python -m hamr.movie verify "$P"
```

Hamr stores matching submissions in `state.json` under `release_reviews`. A negative decision blocks further release of that screening, even if an older copy remains on disk. On the same screening, carry each serious finding forward with the same severity, observation and evidence key, `status` set to `resolved`, the actual fix and verification result. To repair footage, reject the specific take, change its inputs and repeat the affected shot review and cut rehearsal within budget. An old report cannot authorize a changed candidate even when the cut pixels happen to match. A successful release copies the exact rehearsed bytes into `releases/`. Use the current path returned by `verify`.

### Portrait reproducibility

Mark a face shot with `recipe.face` set to true. Strict release requires both of the following shot fields for a face. Adding the same pair to any other character shot opts it in too.

- `portrait_controls` maps `front_matte`, `quarter_matte`, `profile_matte`, `front_finish`, `quarter_finish`, `profile_finish` and `alternate` to seven distinct approved PNG or JPEG files. Use 0°, 45° and 90° yaw. Hold geometry, pose, lighting, camera and resolution constant within each pair. Render the hair untextured for the first pass. Repeat the finished 45° view with one lighting or framing change.
- `rebuild` contains `baseline` and `rebuilt` approval objects for separate uncompressed saved Blender scenes plus `alternate` set to `lighting` or `scale`. For a Hamr render the rebuilt digest must match the actual scene used. For an import the identity reviewer must verify provenance manually. Bring trusted files into the project outside its work folder. Hamr checks pins and headers without executing the scenes.

The `identity_reviewer` compares the rebuilt character with the baseline, spec, stills and moving candidate at matching poses. In the nested `identity` record they enter their name, observation and whether these match. The producer and the artistic reviewer cannot act as that identity reviewer. Independently assess hair outline and directional sheen, wing and lid shading, tapered outer lash clusters, gaze, root attachment during a complete blink, tip motion through a turn and stop, and readability at final framing. Cite at least three frames for the blink and multiple frames for every motion check. A still cannot demonstrate a blink. The four illustrated group references guide art direction only.

For the optional [nine-view policy](https://github.com/icesixgod/awesome-astra-blender-characters/tree/2b54222f8d39db7ba7ae7444d6fec985be7ad5b1), copy `optional_nine_view.nine_view` from the checklist into `rebuild.nine_view`. Supply the saved rebuilt scene's digest, measured camera geometry and a separate approved image per entry. Use one orthographic scale, distance, XYZ target and square image size. Measure azimuth from −Y through −X (90°, nose pointing to image right) in 45° increments from front through 315° at zero elevation. At elevation 90° use azimuth 0° with the nose toward image bottom. The gate checks the declarations, hashes, dimensions and distinct decoded pixels. Inspect the real orientation and framing of each view and record nine separate observations. These checks supplement the motion and identity requirements.

If you have a Hamr `tools/portrait_orbit.py` report, let the importer draft those fields from the actual camera matrices. The first argument is the project root. Both input paths are relative to it.

```sh
python -m hamr.movie nine-view output/camellia-v2 review/V2-orbit/cameras.json builds/V2/tsubaki.blend
```

This read-only command checks the saved scene digest, the eight `az000.png` through `az315.png` views and `overhead.png`, including view orientation, scale, pivot and camera distance. It uses the exporter's orthographic convention and allows 0.00001 absolute error in matrix entries for Blender rounding. It leaves every `approved_by` blank. After reviewing the assets, supply their actual approvals and merge the returned `camera_report`, `rebuilt` and `nine_view` fields into `rebuild`. Hamr rechecks the report and files during planning. Crops such as `roots` and the hairless `gray` controls cannot supply the untextured hair pass.

### What diagnostics can establish

`diagnose` reads the first picture and sound streams of a local MOV or MP4 through Hamr's reference-video reader and FFmpeg. It reports decoded timing, audio offsets and gaps, plus input LUFS and dBTP when FFmpeg supports dedicated loudness output. A null reading may indicate digital silence or unavailable measurement. It flags irregular cadence, suspected black or frozen intervals from 150 ms and quiet intervals below −50 dB from 250 ms. Audio intervals snap to the nearest picture boundary. `--allow-no-audio` is only for standalone inspection of silent references.

The gate adapts the review and CG guidance in the supplied `astra-cinematic-video(1).zip`. Diagnostics have no artistic vote. The form validates links, completeness and reviewer declarations. It cannot authenticate reviewers, infer whether a person actually watched a clip or prove a rebuild from a file header. The tests use synthetic media for protocol checks. No paired evaluation of the supplied workflow has been performed.

## Author a project

Copy either example into a directory with the source files. Edit that copy. For your own music skip `demo`. Paths are relative to the project, stay inside its directory and cannot point into its work folder. Unknown fields, duplicate keys and remote sources are rejected.

| Field | Version 1 contract |
| --- | --- |
| `fps`, `rate` | Integer 1–60 fps and 8,000–96,000 Hz. Width and height are even, 16–4096. |
| `master`, `stems` | Local RIFF WAV, format tag 1, mono or stereo PCM16. All tracks cover exactly the full cut at the declared rate. The first successful plan locks the original master by file hash. Start a new project to change it. |
| `beats` | Optional strictly increasing sample indices inside the master. These are editorial markers supplied by the author. |
| `character` | Hamr YAML `spec`, stable written `canon`, optional approved PNG or JPEG `references`. Each shot can also carry its own references. |
| `shots` | Unique lowercase identifiers. Adjacent half-open frame ranges `[start,end)` from zero, at least two frames each. The end of the cut must land on a whole sample. |
| `source.type = hamr` | Camera `arc`, `push` or `pullback` with action `wave` or `nod`. A recipe can set exposure in EV and the pullback midpoint. |
| `source.type = native` | Only `native/hamr-shot/build/hamr-shot` in this checkout. Absolute start, count up to 3,600, final index up to 999,999. Unsigned 32-bit seed, camera `locked`, `drift` or `push`, wind 0–2, yaw ±20°, pitch ±10°, vertical fov 30–70°. No executable paths, shell or extra arguments from JSON. |
| `source.type = import` | A provenance string `origin` and an approved local `clip`. Require exactly one silent H.264 yuv420p square-pixel MOV or MP4 track, zero origin, matching resolution, frame count and constant frame times. The technical profile rejects undeclared static clips. |
| `budget` | Explicit `max_attempts_per_shot`, cumulative `max_total_frames` and `external_cents` fixed at 0. Includes failed, interrupted and imported jobs. |

An approval object has `path`, the complete lowercase `sha256` and `approved_by`. Compute the digest with `shasum -a 256 file.mov`. Replace the example placeholders with the input's real provenance and digest.

```json
{
  "type": "import",
  "origin": "Local animation pass by the layout team",
  "clip": {"path": "layout.mov", "sha256": "<64 hex digits>", "approved_by": "<owner>"}
}
```

Approval to use a reference is distinct from approving the edited take. The `handoff` command copies accepted motion, first/middle/last stills, character YAML, approved images, exact WAV slices, prompt and cues into a portable offline directory. This is the exchange point for a local model or another artist. Bring their finished silent clip back through `import` for a new review.

The sample boundary for frame `f` is `floor(f * rate / fps)`. Each slice uses the two absolute boundaries so fractional lengths cannot accumulate drift. `python -m hamr.movie align reference.wav observed.wav` measures waveform lag in roughly half-second windows. Positive lag means the observed track is late. Use matching clocks, channel counts and lengths of at least 250 ms. Silence, ambiguous matches, poor correlation and delays beyond ±100 ms can fail the measurement. It cannot judge lip motion or correct drift.

## Direct a shot with a recipe

Each optional `shot.recipe` is version 1. The [Tidegate manifest](../examples/tidegate.movie.json) supplies all three. Specify the subject, composition, first and last camera views, lighting, palette, sound and optional local cue frames. Set `face` for hair silhouette, directional highlights, eyeliner, eyelids and a readable blink. Keep `edge_optics` off for faces. Choose `style` as `stylized` or `naturalistic` to change the review standard. Recipe reviews require a witness frame and record its exact master sample.

| Recipe | Direction and actual scope | Source of the idea |
| --- | --- | --- |
| `atmospheric_space` | Choose `layout` or `detail`. Relate shafts, bounce and reflections to the same source. Optional subtle peripheral color separation. Hamr applies the camera and fixed exposure. | Inferred from the public [Afterlight implementation](https://afterlight-piscine-des-ormes.openai.chatgpt.site/). No author prompt was recovered. |
| `reflective_environment` | Define a `surface`, depth layers and motion cues. The native lake applies wind, reflections and camera controls. The contact event and ambience remain directions. | Inferred from the public [Floating Life implementation](https://guizang-isle.op7418.chatgpt.site/). No author prompt was recovered. |
| `continuous_scale_reveal` | Define a `surface` and an interior `reveal_frame`. One continuous pullback reaches its midpoint there. A reflected image resolving into a wide view is an artistic instruction. | Original adaptation of the structure of [a publicly disclosed prompt](https://x.com/bai_kang14431/status/2131725052747931925). |

Only the compiled `controls` drive local generation, slicing and timing. The `prompt`, separate sound and subtitle cues and `prompt_only` entries guide later work. The camera descriptions do not construct new locations. The pilot uses a stylized rig and a lantern stage. It does not create a shared pier, detailed eye reflection, contact splash, ground plane, additional effects track or burned subtitles. These are technical blocking tests. No specific model's output or cost is assumed.

## Link reference observations

Use the independent local reference analyzer on footage you can use. Inspect the report and stills, then select one measured window. For a clip with cuts at 0.5 and 1 second,

```sh
python -m hamr.reference_video "$CUT" output/review-window --cut 0.5 --cut 1
python -m hamr.movie evidence output/review-window/analysis.json "$CUT" s002 --by "$REVIEWER" --note "$FINDING"
```

Place the returned object in the target `recipe.evidence` list. The command checks the source digest and preserves the report's time base and half-open PTS interval, including variable-rate sources. The observation appears in the compiled brief and changes the review token. This does not authorize copying source footage into the edit or reconstruct a private author prompt.

This workflow draws on [Slopcore](https://github.com/obie/slopcore) and [Escape Velocity](https://claudia.gallery/record/escape-velocity/readme/) for finished-song planning, stable character descriptions and independent review. The reference boundary follows the storyboard and review ideas in [GPT-code-video-skills](https://github.com/zhenbai123/GPT-code-video-skills). The movie workflow does not install skills. The [review example](https://x.com/alin_zone/status/2131613273611247986) informed the request for specific causes of unwanted synthetic motion. Treat [an existing dance edit](https://x.com/MiraMusic_AI/status/2131577164231512152) as editing evidence. Neither a [tool list](https://x.com/xikhar/status/2131710174582960467) nor a [reported production time](https://x.com/bravebass/status/2131555045951066142) establishes a reproducible model configuration.

## Resume and inspect

The sibling `movie.json.work/` folder contains `state.json`, snapshots under `assets/`, exact `audio/` slices, shot `requests/`, editable `scenes/`, silent `clips/`, reviewed `handoffs/` and `exports/`. Edit the source JSON and assets outside this folder. Keep the workspace with the project. A local lock serializes workers per project. Each job reserves its budget before executing. Job keys include relevant source parameters, tool identity and native binary bytes where applicable. Cut or brief changes invalidate only the affected approvals when the underlying media is reusable.

After a failed or interrupted attempt, inspect the recorded error and artifacts. For a known incomplete job with no published result, run `python -m hamr.movie render "$P" --shot "$SHOT" --retry`. An unregistered existing output or a changed clip stops the workflow. Preserve it for inspection and restore the corresponding trusted workspace backup. No automatic resubmission, substitution, trimming or silence padding occurs.

## Reproduce the checks

```sh
RUN_BLENDER=1 RUN_NATIVE_SHOT=1 python -m pytest -q -rs tests/test_movie_*.py
python -m ruff check src/hamr/movie tests/test_movie_*.py
```

On the Apple Silicon checkout with Blender 5.3.1 and FFmpeg 9.1, both two-second demos decoded to 48 distinct video frames at 384×216 and 24 fps, with exactly 96,000 mono samples at 48 kHz. Decoded PCM SHA-256 was `b693d023c3dd2c2434b4621bdcb7a2a7fb72ed1deeb91f83044702a7437c0330`. A repeated wide take in Lantern Cue was rejected. Assembly stopped until the second shot alone was replaced with the closer move and reviewed. After a camera adapter extension, both approved takes were rendered again and the assembled MOV reproduced SHA-256 `0f838d3f1416062de6aa1ab20ea4c64b0e8d7fa4bf1aec527a5e6de20511e37b`. File hashes can vary across renderer builds.

Tidegate exercised absolute native frames 12–23. Rebuilding the C++ binary invalidated only the lake job. The archived technical run used native SHA-256 `99e165dc8cccb92d1cc996a5e081b1a1b8a677dc9c20ec1a0706d69cdd1b6985`. The three-shot master MOV had SHA-256 `67bbe425ec14501824ea6cb98cafbe301f6baad23b79d13fa38d7946fac02316`. The manual reference analysis placed the lake at PTS 6144–12288 on a 1/12288 time base. Both viewing copies retained the original PCM digest with zero measured lag across all four windows.

Read-only checks on the Tidegate preview measured −19.11 LUFS and −4.07 dBTP without audio timestamp gaps. The Moonrelay turn comparison decoded to 32 frames at 12 fps and had no sound track. Inspect it with `python -m hamr.movie diagnose output/moonrelay-flow/review/Turn.mp4 --allow-no-audio`. Neither the comparison nor the nine-view orbit is a release approval.
