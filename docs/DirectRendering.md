# Matched Metal and Cycles shots

For independently authored characters and local objects, see [authored shots](AuthoredShots.md). Select `astrally direct render` with `--backend metal` for a native triangle sequence or `--backend blender` for a trusted scene.

For a local rig or an animated portrait follow [the character comparison](CharacterComparison.md). It uses `astrally direct character` with a separate input contract and reads evaluated geometry. The environment commands below do not import actors.

Use `astrally direct` for local look development on rocky lake environments.
Astra writes one art brief, examines both renders at the same time and size,
and records an explicit visual decision. Only the chosen renderer receives
the full job. Existing Blender character commands and the
[CPU native lake worker](NativeShot.md) keep their original behaviour.

This route uses the installed Astrally package, Apple clang with C++20 and
Objective-C++, macOS Metal and Metal Performance Shaders (MPS), Blender
with CPU Cycles and compositor nodes, Python with NumPy and Pillow, FFmpeg
with libx264/AAC and ffprobe. The tested combination used Apple M6, clang
21, Blender 5.3.1 and FFmpeg 9.1. No online assets, credentials or generation
services are needed. Local rendering work remains inside a fresh take folder.

## Make and inspect a pair

Run in the project environment. Use a different path for each new brief and take.

```sh
project=output/astrally-direct/dawn-study
astrally direct probe
astrally direct init "$project"
astrally direct schema > "$project/schema.json"
# Edit scene.json before rendering.
take="$project/take-01"
astrally direct mock "$project/scene.json" "$take"
```

The probe runs a real Gaussian impulse test and records the Metal device,
command completion and centre/adjacent values. If Metal access is unavailable,
the native command fails. Run `mock ... --only metal` to inspect the GPU renderer
without launching Blender or `--only cycles` for a Blender-only diagnostic.
A single render has status `isolated`. A failed renderer produces `failed` and
a nonzero exit code. Both cases are ineligible for selection.

Read the locked reference observations in `$take/scene.json`. Inspect
`comparison.png` at native size, Metal on the left, Cycles on the right.
Look through **all** consecutive frames in `metal/` and `cycles/` for shimmer,
changes in silhouette and continuity. The contact sheet contains only the
first, middle and last pairs. To loop the complete mock interval locally,
set the start and fps to the brief values. The example uses 32 and 24.

```sh
ffmpeg -nostdin -v error -n -framerate 24 -start_number 32 \
  -i "$take/metal/frame-%06d.ppm" -framerate 24 -start_number 32 \
  -i "$take/cycles/frame-%06d.png" -filter_complex hstack \
  -an -c:v libx264 -crf 14 -pix_fmt yuv420p "$take/pair.mp4"
```

Read `comparison.json` for the differences in shading, device, frame hashes,
luma range, near-black/white fractions, repeats and sudden frame deltas.
Wall time includes startup and compilation. GPU milliseconds in
`metal/proof.json` cover command execution. Keep timing separate from the
visual decision. A smooth difference curve can also describe a low-detail
blurred image. It gives no automatic approval.

## Record the decision and finish

Astra or the reviewing artist fills a copy of `review-template.json`
after inspecting the actual images. Preserve its comparison hash. Name the
reviewer and give a concrete rationale. For **each** backend, record
`quality`, `reference` and `motion` with a nonempty `observation` and verdict
`pass`, `repair` or `unassessed`. For example, one reference observation
could mention whether the bright path beneath the sun stays visible between
both banks. Do not carry observations across revised frames.

| Decision | Winner | Consequence |
| --- | --- | --- |
| `select` | `metal` or `cycles` | Both fully assessed, every winning axis passes. Locks the review and backend. |
| `hold` | `null` | More evidence is needed. No final render. |
| `abstain` | `null` | No preference claimed. No final render. |
| `revise` | `null` | Diagnose the mismatch, change the brief or renderer, render a fresh pair. |

```sh
cp -n "$take/review-template.json" "$project/assessment-01.json"
# Fill the assessment from the images, including the comparison digest.
astrally direct decide "$take" "$project/assessment-01.json"
# Only after select
astrally direct finish "$take"
astrally direct verify "$take"
```

The command checks the snapshot of the scene, shared packet, source files
under `hamr.direct`, both sets of frames and proof files, editable blend and
sheet against the reviewed manifest. Changes to the source or frozen artifacts
require a new pair. The initial authoring file outside the take stays editable.
`review.json` and `selection.json` lock the visual choice. A deferral is
saved separately. Final output is create-only. A failed take is retained for
diagnosis, so use a fresh run for a retry. There is no fallback to the other
engine. Preserve the independent digest of `receipt.json` in the production
log if auditability matters. Local hashes detect stale files and accidental
mixups. Anyone who can rewrite all records could also recompute those hashes.

`final/` contains the selected source frames, packet, device proof and
`delivery.json`. A Cycles take includes an editable `scene.blend`. Edit the
JSON and produce a new pair to include artistic changes in the comparison.
Blank or corrupt frames, duplicate frames or unusually abrupt jumps stop this
continuous-shot workflow before mux. A motion cut or intentional still
needs a different review policy.

The existing Astrally movie utilities verify a picture-only H.264 MOV,
stereo 48 kHz PCM16 `ambience.wav` and `master.mov` against decoded frame
hashes, samples and timestamps. `preview.mp4` is H.264/AAC for playback.
Its decoded timestamps and counts are checked independently. The RGB source
frames retain the rendering detail before 4:2:0 conversion. Keep those
frames for work requiring RGB precision. A verified output remains a
**candidate** until the decoded result has had an artistic review.

## Edit the common scene

The versioned `astrally.shore/1` JSON is the supported authoring interface.
`astrally direct schema` prints the allowed fields and bounds. The example
is an original procedural design. The reference is a locked list of textual
art observations. This version performs no image registration, photographic
likeness scoring, mesh import, character animation or external simulation.

* Coordinates use metres, Z up, positive Y toward the horizon, water at Z=0.
  Set camera `eye`, `aim`, `end_eye`, `end_aim` and horizontal FOV in degrees.
  The path uses cubic smoothstep over the full timeline. Camera and aim
  positions are sampled at the absolute frame, even inside a short mock.
* The normalized vector toward the sun, its energy and linear RGB colour,
  sky, fog density per metre, EV exposure and bloom are shared. Both display
  transforms target Standard sRGB. Materials expose rock colour, wetness,
  water colour, roughness, wave amplitude and wind.
* Each of four ridges stores Y, X minimum, X maximum and 41 equally spaced
  nonnegative elevations. Check the outermost camera rays at both ends of
  the dolly. If a strip edge is visible, extend its authored span and
  resample its elevations. Up to 12 rotated boulder envelopes, 8 anchored
  reed clusters and 40 pines define major features. Boulder yaw is in radians.
  The two implementations use different microgeometry inside those bounds.
* Frames are numbered from zero. A slice covers `[mock_start, mock_start +
  mock_count)`. Scene time is `time_origin + frame / fps`. Use 24, 25, 30,
  48, 50 or 60 fps, 3–600 frames, an even raster up to 2,073,600 pixels,
  and a mock raster with identical aspect ratio. Audio starts at sample zero
  of the cut and spans exactly `48000 * frames / fps` samples per channel.
  Seeded stereo ambience uses the wind and water controls. Individual wave
  crests have no synthesized contact events.

## Implementation and fidelity

[scene.py](../src/hamr/direct/scene.py) emits one internal numeric packet
per render interval. Its 128 float4 slots contain camera/time (0–1), light
and look (2–9), ridge spans and elevations (10–54), boulders (55–78),
reeds (79–86), and pines (87–126). Slot 127 is reserved. Between mock and
full render the frame clock, framing, material inputs and anchors stay fixed.
The raster size, bloom radius in pixels and sample count change. Four and
twelve samples per pixel have different meanings for the two integrators.

[host.mm](../src/hamr/direct/host.mm) compiles the bundled
[shore.metal](../src/hamr/direct/shore.metal) at runtime and executes it
directly on the local device. The first kernel computes camera rays, one
reflected ray, directional waves with a Schlick Fresnel term, weathered
stone intersections, layered mist and cutout vegetation. Linear RGBA16Float
highlights go through MPSImageGaussianBlur. The final kernel composites
bloom, converts to sRGB and writes to a shared RGBA8 texture for PPM readback.
The executable takes no scene-supplied shader through the public CLI.

[cycles.py](../src/hamr/direct/cycles.py) builds independent mesh geometry,
material nodes, animated water normals, reed shape keys and CPU Cycles
lighting. The compositor uses denoising and glare. The sky has a warm
dawn gradient, and a separate restrained specular light limits the sun path.
In very cool scenes that tint can conflict with the requested palette.
Both routes use approximations for atmospheric scattering, shoreline
contact and water. Neither performs a fluid or botanical simulation.
The editable geometry and view-dependent silhouettes warrant inspection
on each camera change.

## Recheck locally

```sh
PYTHONPATH="$PWD/src" .venv/bin/python -B -m pytest -q tests/test_direct_*.py
RUN_DIRECT_PAIR=1 RUN_DIRECT_METAL=1 PYTHONPATH="$PWD/src" \
  .venv/bin/python -B -m pytest -q tests/test_direct_host.py tests/test_direct_pair.py
```

The second command requires real Metal/MPS access. It exercises the
installed CLI, actual Cycles and MSL renders, and a native-only seek with
Blender deliberately unavailable. Automated tests leave the visual choice
to an explicit review of rendered evidence.
