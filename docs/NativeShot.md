# Native lake shots

Hamr can render a silent environment cutaway locally with C++17 and feed the
frames into its movie worker. The scene is a sunset lake with rippling water,
a vermilion gate, distant ridges and wind-driven reeds. It uses a single CPU
thread. The renderer needs no external assets, network, GPU or Blender.

The original look remains the default (`lake-v1`). For animated sunlight,
coherent wind and camera comparison, use [lake-v2](#shared-world-state).
[The local shot skill](../native/hamr-shot/SKILL.md) describes the review loop.
It can be read directly in the checkout. No global skill installation is required.

## Build and try it

Run from the checkout. Use the system C++17 compiler and Make. The movie
commands also use the project Python environment and FFmpeg with libx264 and
ffprobe. Use a new output directory for a new take.

```sh
make -C native/hamr-shot
bin=native/hamr-shot/build/hamr-shot
"$bin" --help
dir=$(mktemp -d /tmp/hamr-lake.XXXXXX)
"$bin" --out "$dir/frames" --width 768 --height 432 --fps 24 \
  --start 0 --count 72 --seed 7 --camera locked --wind 1.15 \
  --yaw 0 --pitch -2 --fov 38

ffmpeg -nostdin -v error -xerror -n -threads 1 -framerate 24 -start_number 0 \
  -i "$dir/frames/frame-%06d.ppm" -frames:v 72 -an -c:v libx264 -crf 14 \
  -pix_fmt yuv420p -threads 1 -movflags +faststart "$dir/lake.mp4"
ffmpeg -nostdin -v error -xerror -n -threads 1 -i "$dir/lake.mp4" -filter_threads 1 \
  -vf "select='eq(n,0)+eq(n,14)+eq(n,36)+eq(n,60)',scale=512:288:flags=lanczos,tile=2x2:padding=3:color=0x161724" \
  -frames:v 1 -threads 1 "$dir/contact.png"
```

The PPMs retain the rendered RGB bytes. The MP4 is a compressed preview. For
production, the movie worker validates each raster, encodes silent H.264 in MOV
and checks the decoded timestamps. The movie project owns audio and review.

## Classic worker and manifest

The worker resolves `native/hamr-shot/build/hamr-shot` from the checkout. In
a shot, set `source` to the following object. The scene uses only the controls
in this object, the video dimensions, frame rate and absolute shot range.

```json
{
  "type": "native", "seed": 7, "camera": "drift", "wind": 1.15,
  "yaw": 0, "pitch": -2, "fov": 38
}
```

Try the lake shot in [Tidegate](../examples/tidegate.movie.json) without
rendering its other shots. The mixed project also checks the local Blender
toolchain for its character shots. The second identical render reuses the
existing candidate. This command does not approve or publish a film.

```sh
work=$(mktemp -d /tmp/hamr-native-project.XXXXXX)
.venv/bin/python -m hamr.movie demo examples/tidegate.movie.json "$work/demo" \
  --character examples/tsubaki.yaml
.venv/bin/python -m hamr.movie render "$work/demo/movie.json" --shot lake
.venv/bin/python -m hamr.movie render "$work/demo/movie.json" --shot lake
```

## Frame contract

Pass separate argument strings, with one value per flag. Only `--out` is
required for direct CLI runs. The movie manifest also requires a seed. Integer
ranges are inclusive.

| Argument | Default | Accepted values |
| --- | --- | --- |
| `--out` | required | Local directory, created if absent |
| `--width`, `--height` | 640, 360 | Even integers from 16 to 4096 |
| `--fps` | 24 | Integer from 1 to 60 |
| `--start` | 0 | Absolute zero-based frame index from 0 to 999999 |
| `--count` | 1 | Integer from 1 to 3600, with start + count ≤ 1000000 |
| `--seed` | 7 | Integer from 0 to 4294967295 |
| `--camera` | locked | `locked`, `drift` or `push` |
| `--wind` | 1 | Strength from 0 to 2 |
| `--yaw`, `--pitch` | 0, −2 | Degrees from −20 to 20 and −10 to 10 respectively |
| `--fov` | 38 | Vertical field of view from 30 to 70 degrees |

- For shot interval `[start, end)`, pass `--start start --count (end - start)`.
  Frame `i` is evaluated at `i / fps` seconds and named `frame-%06d.ppm`
  using `i`. For example, frames 12 through 23 use `--start 12 --count 12`
  and FFmpeg input options `-framerate 24 -start_number 12` at 24 fps. Output
  clip timestamps start at zero. The movie workflow requires at least two
  frames per shot and rejects frozen clips.
- Each file is binary P6 with header `P6\nWIDTH HEIGHT\n255\n` and exactly
  `3 * width * height` RGB bytes, top row first. Plan disk usage accordingly.
  Use a local filesystem supporting hard links. Successful exit is zero.
  Invalid options, collisions or I/O failures return nonzero with stderr.
- The CLI checks the requested names before rendering and publishes each
  complete frame exclusively. After interruption, verify completed frames
  and request missing ranges only. A crash may leave a `.part.PID` file.
  Give the movie worker a fresh staging directory for each full invocation.
  It checks for exactly the requested files.
- For repeatability, keep the binary, platform and controls fixed. Record the
  binary hash and all arguments except the output path. Different compilers or
  math libraries may round differently. The worker also fingerprints its adapter
  and FFmpeg version.

## Classic scene scale and limits

[Motion](../native/hamr-shot/motion.hpp) uses metres, +Y up and +Z forward.
The eye starts 1.15 m above the mean water plane. Drift moves laterally by up
to 0.28 m with a compensating pan. Push eases forward by up to 0.55 m. Both
follow the absolute clock, so a push started late in a project may already
have settled. The default framing is composed for 16:9.

[Water and light](../native/hamr-shot/lake.hpp) use twelve travelling wave
bands, deep-water gravity dispersion, procedural wavefront variation and a
distance filter to suppress subpixel ripples. A Schlick Fresnel blend uses
a water index of 1.333. Reflected rays sample the same directional sky,
enlarged sun, ridges and gate as the camera. The gate uses analytic relief
on a plane 23 m away. [Reeds](../native/hamr-shot/reeds.hpp) sit about
2–5 m away. Tapered strokes follow projected stems. A delayed gust bends
stalks with a squared height factor, fixing the root position and tangent.
The main tip moves laterally by at most 0.18 × wind × stalk height from
its rest shape. Zero wind and a locked camera provide a still control.

These are physically inspired approximations. The water displaces normals
on a mean plane. Reeds have short contact reflections. This fixture has no
fluid solver, path tracing, collisions, general scene importer or character
animation. Character shots use the separate Hamr adapter.

## Reproduce the checks

```sh
RUN_NATIVE_SHOT=1 .venv/bin/python -B -m pytest -p no:cacheprovider -q -rs \
  tests/test_native_shot.py tests/test_movie_media.py tests/test_movie_native.py \
  tests/test_movie_workflow.py
```

On dkcmini2k26, macOS arm64 with Apple clang 21 and FFmpeg 9.1, these tests
passed in the working tree based on `0613403`. A disposable build that reset
the clock at each slice failed the restart check at frame 2.

The local sample from the commands above is under
`native/hamr-shot/output/lake-99e165dc/`. Build and output directories are
ignored by Git. `proof.json` records hashes and measured timing for this run.

| Check | Observed |
| --- | --- |
| Render, repeat and resume | 72 identical file pairs. Separate ranges [32, 36) and [28, 32) matched the full render byte for byte. |
| Locked motion | 156,968 of 331,776 pixels differed by at least four gray levels between frames 0 and 36. |
| Controls | Seed 8 changed 238,066 pixels at frame 0. Wind 0 changed 156,544 pixels and produced two identical still frames. |
| `lake.mp4` | 72 distinct decoded frames at 768 × 432 and 24 fps, 36,864 ticks at 1/12,288 s, exactly 3 s. |
| `contact.png` | Decoded frames 0, 14, 36 and 60, in reading order. |
| `tidegate-lake.mov` | Worker frames [12, 24) at 384 × 216 and 24 fps, 12 distinct decoded frames in 0.5 s. Repeating the request spent no additional attempts. |

## Shared world state

Choose `--scenario lake-v2` explicitly. The renderer derives the changing sky,
gate lighting, shadow, reflected light, waves and reed poses from one state per
sample. The camera and display curve stay fixed unless the camera is animated.
This example compresses a sunset into four seconds. Use a lower sun rate for
a slower passage of time.

```sh
make -C native/hamr-shot
bin=native/hamr-shot/build/hamr-shot
take=$(mktemp -d /tmp/hamr-shared.XXXXXX)
"$bin" --scenario lake-v2 --out "$take/frames" --width 640 --height 360 \
  --fps 24 --count 96 --seed 7 --camera locked --wind 1.15 --sun-rate -3.4 \
  --trace jsonl > "$take/state.jsonl"
ffmpeg -nostdin -v error -xerror -n -threads 1 -framerate 24 -start_number 0 \
  -i "$take/frames/frame-%06d.ppm" -frames:v 96 -an -c:v libx264 -crf 14 \
  -pix_fmt yuv420p -threads 1 -movflags +faststart "$take/sunset.mp4"
.venv/bin/python -B native/hamr-shot/review.py --out "$take/review"
```

### Scenario protocol

The executable accepts the existing frame contract plus these additional flags.
Only `--scenario` is valid for both versions. Unknown versions, duplicate flags,
nonfinite values and V2 controls on V1 fail before rendering. Numerical limits
are inclusive.

| Flag | Default | Meaning |
| --- | --- | --- |
| `--scenario` | `lake-v1` | `lake-v1` preserves classic pixels, `lake-v2` enables shared lighting and directional wind |
| `--epoch` | 0 | Simulation time at sample zero, 0 to 86400 seconds |
| `--sim-rate` | 1 | World seconds per sample second, 0 to 8 |
| `--sample-offset` | 0 | Temporal offset in frames, −0.5 to 0.5 |
| `--sun-altitude` | 13 | Initial elevation, −6° to 78° |
| `--sun-azimuth` | 8 | Initial bearing, −180° to 180° |
| `--sun-rate` | −3 | Elevation change per simulated second, −10° to 10° |
| `--wind-heading` | 65 | Direction of travel, −180° to 180° |
| `--wind-rate` | 1 | Wind clock multiplier, 0 to 4 |
| `--trace` | off | `jsonl` emits one diagnostic record to stdout per published frame |

The adapter can pass these typed values as individual CLI argument pairs. Include
the scenario, every world and camera parameter, seed, render settings, absolute
indices and binary hash in job identity. Preserve the existing PPM-only output
folder. Store diagnostic stdout elsewhere. The classic Python manifest adapter
was left unchanged. Its `source.type = native` currently selects V1. For V2 use the
CLI and the movie media APIs below, or supply the silent shot via the existing
[approved import protocol](MovieWorkflow.md#author-a-project).

### How one sample becomes an image

1. [FrameTime](../native/hamr-shot/scenario.hpp) maps the absolute integer index
   to `sample = (index + sampleOffset) / fps`. Camera motion uses sample seconds.
   World time is `epoch + simRate * sample`. The offset can sample just before
   time zero. It does not change the output presentation timestamp. One temporal
   sample per frame is drawn. Four spatial samples smooth edges.
2. [SceneState](../native/hamr-shot/scenario.hpp) evaluates both forcing functions
   at that world time. No previous frame is needed. Sun elevation clamps to
   [−6°, 78°] and azimuth advances 0.55° per degree of descent. Both headings
   increase from +Z towards +X. This is an art-directed arc, without location
   or astronomical ephemerides.
3. The optical path uses `1 / sqrt(0.0025 + max(0, sin(elevation))²)`. The
   relative RGB beam decays exponentially using three optical thicknesses.
   Symmetric molecular and forward aerosol phase terms shape an approximate sky.
   The same procedural ridgeline used in the visible background masks direct
   illumination, while sky color persists past sunset. This is a compact
   single-scattering approximation with a stylized solar disc and fixed exposure.
   It has no spectral calibration, multiple scattering, cloud transport or
   automatic exposure.
4. [Lake](../native/hamr-shot/lake.hpp) lights the gate, projects softened post
   and lintel shadows onto the mean water plane and uses the same sky for
   reflection rays. A narrow rough highlight follows the reflected sun.
   The shadow is an analytic proxy affecting direct light in the water.
   It omits the rope, plant shadows and interreflection.
5. A shared directional gust travels across world coordinates at approximately
   2.17 m per wind second. It modulates the band-limited normal field and bends
   the anchored stems with a height-dependent lag. The wave carriers retain
   their individual dispersion. The model has no two-way interaction between
   plants and water. The relaxed and wind-bent poses share the same root.
6. [The CPU renderer](../native/hamr-shot/main.cpp) projects the scene, combines
   linear RGB contributions, applies a fixed display curve, then atomically
   publishes one PPM. Camera or lighting changes never use wall-clock timing.

Trace vectors are XYZ or relative linear RGB. `beam` is the atmospheric beam
and `direct` includes the ridge's visibility. `post_shadow` is geometric occlusion
at (−2.55, 0, 20) m. `normal` samples a 1 cm footprint at (−1.54, 0, 3.07) m.
`tip_m` is the displacement of a 1 m test stalk at that point. Projected points
store pixel X, pixel Y and pixels per metre. The trace is a set of probes.
Reproducing the scene requires the full scenario arguments.

### Check causality and depth

Use a locked camera and compare times 0 and 3 seconds. Set `--sun-rate 0` to
freeze sky and gate shading while the wind changes reflection geometry. Use
`--wind-rate 0` to hold the wind field at its initial phase while the sun moves.
Use `--wind 0` to flatten the surface and remove wind displacement. With
`--sim-rate 0`, the camera can still move. The [math probes](../native/hamr-shot/test_physics.cpp)
and [black-box tests](../tests/test_native_shot.py) check these dependencies.

The [comparison tool](../native/hamr-shot/review.py) fixes the seed, sun vector,
lens, frame time and calm water. The first two panels of `review/compare.png`
show the classic lake and V2 at the same camera. `difference.png` contains
absolute RGB differences between those panels. The third panel uses V2 with
a translated camera and compensating pan. `comparison.json` checks that light and
wind remain fixed and reports projected parallax. The near bank should travel
farther than the gate. A color difference alone cannot establish fidelity.
The scene is procedural. It does not recover a unique 3D world from a photograph.

### Exercise Hamr media assembly

Use the middle 48 frames of the four-second render with Hamr's two-second test
score. The intermediate MOV has a silent track and a local zero origin. The
master is a technical check with audio and carries no approval decision.

```sh
ffmpeg -nostdin -v error -xerror -n -threads 1 -framerate 24 -start_number 24 \
  -i "$take/frames/frame-%06d.ppm" -frames:v 48 -an -c:v libx264 -qp 0 -g 1 \
  -pix_fmt yuv420p -threads 1 "$take/shot.mov"
.venv/bin/python -B - "$take" <<'PY'
from pathlib import Path
import sys
from hamr.movie import audio, media

root = Path(sys.argv[1])
audio.demo_score(root)
args = ([root / "shot.mov"], root / "master.wav", root / "sample-master.mov")
video = dict(counts=[48], fps=24, width=640, height=360)
report = media.assemble(*args, **video)
assert report == media.verify(*args, **video)
print(report)
PY
```

### Adapter boundary and references

The CPU path is the reference. A possible Apple adapter would receive the same
sample state and camera projection, upload immutable uniforms and produce a
linear color buffer before display mapping. Require a real Metal device, a
successful shader dispatch and readback, then compare the same cameras, timed
probes and decoded clip against the CPU run with explicit numerical tolerances.
The process on this Mac reported zero devices through `MTLCopyAllDevices()`.
No Metal, Vulkan or CUDA backend was built. No acceleration claim is made.

These sources informed the design. This change adds original C++ and Python.
No upstream packages, shaders, scripts or media were installed or copied.
License labels describe the linked projects. Check individual files and
third-party credits before any future reuse.

| Reference | Application to Hamr |
| --- | --- |
| [CppStudio](https://github.com/tarkansarim/CppStudio) · [Unlicense](https://github.com/tarkansarim/CppStudio/blob/main/LICENSE) | Separate backend-specific verification from the portable scene. Its Vulkan-first and CUDA guidance does not establish Mac support. |
| [MiniMax shader-dev](https://github.com/MiniMax-AI/skills/blob/main/skills/shader-dev/SKILL.md) · MIT | Compare [water](https://github.com/MiniMax-AI/skills/blob/main/skills/shader-dev/techniques/water-ocean.md) and [sky](https://github.com/MiniMax-AI/skills/blob/main/skills/shader-dev/techniques/atmospheric-scattering.md) approaches. Here the water uses analytic slopes and an index-derived Fresnel coefficient. |
| [shader-skills library index](https://github.com/gokayfem/shader-skills/blob/main/skills/shader-art-coding/references/library-index.md) · MIT | Separate wave dispersion, atmosphere and tone mapping into testable functions. |
| [Bruneton atmospheric scattering](https://ebruneton.github.io/precomputed_atmospheric_scattering/atmosphere/functions.glsl.html) · [BSD-3-Clause](https://github.com/ebruneton/precomputed_atmospheric_scattering/blob/master/LICENSE) | Distinguish transmittance, sky radiance and illumination. The precomputed scattering tables remain outside this implementation. |
| [Filament](https://github.com/google/filament) · [Apache-2.0](https://github.com/google/filament/blob/main/LICENSE) | Candidate for a separately measured Apple Metal integration. |
| [unrender](https://github.com/chingswy/unrender) · MIT | Compare an aligned view before moving the camera to inspect depth. |
| [Three.js Cinematic Skill](https://github.com/michaelheina/threejs-cinematic-skill-for-agents) · MIT | [Offline sampling](https://github.com/michaelheina/threejs-cinematic-skill-for-agents/blob/main/skills/threejs-cinematic-scenes/references/offline-render.md) and [exposure stability](https://github.com/michaelheina/threejs-cinematic-skill-for-agents/blob/main/skills/threejs-cinematic-scenes/references/post-chain.md). Hamr chooses fixed exposure for random access. |

The local verification bundle is under `native/hamr-shot/output/shared-5ce4f93d/`.
The original bundle and classic CLI remain available. A rebuilt executable
changes the movie worker's job key even if its classic pixels match.
