# Build an avatar on macOS

Install [Blender](https://www.blender.org/download/) in Applications. From the Hamr checkout, use Python 3.10 or newer. This example uses [uv](https://docs.astral.sh/uv/).

```sh
uv venv --python 3.12
uv pip install .
source .venv/bin/activate
hamr check-env
hamr build examples/minimal.yaml --format blend
open -a Blender output/quick_avatar.blend
```

Choose **Render → Render Image** for a lit portrait. Select the character and open **Object Data Properties → Shape Keys** to try the five face controls. The **Humanoid** armature has 25 bones. Enable viewport overlays to see them in Pose Mode.

Hamr checks `--blender-path`, then `BLENDER_PATH`, then the shell search path, then Applications and your home Applications folder. Both overrides accept an executable or a macOS app bundle.

```sh
hamr check-env --blender-path "/Applications/Blender.app"
```

## Try colors without rebuilding

```sh
hamr build examples/minimal.yaml
hamr inspect output/quick_avatar.vrm
hamr variants output/quick_avatar.vrm Hair 8246FA 009C90 E37741 -o output/colors
hamr verify-rig output/colors/quick_avatar_hair_8246fa.vrm
```

Use an exact material name from `inspect`. Each swatch creates a separate VRM or GLB with a new base color. Textures still multiply that color. The original stays untouched and existing variants are never overwritten. For a new pose, geometry, texture or editable scene, run a full build. Choose a new output directory to keep hand edits to an existing build.

## What the starter covers

The default Mac build uses the built-in stylized character. It uses height, skin color, eye size and color, hair length, volume, root color, selected style variations and the first outfit’s colors. All presets share the starter’s body and tunic. Advanced proportions, individual garments, texture generation and spring physics require a different workflow.

Use `--base mblab` for the optional MB-Lab workflow or `--base path/to/model.glb` for an existing mesh. VRM import and custom-base VRM export require the [VRM add-on](https://vrm-addon-for-blender.info/en-us/). The starter writes VRM 1.0 humanoid, expression and look-at data directly. Review usage permissions before publishing. The starter uses the [VRM defaults](https://github.com/vrm-c/vrm-specification/blob/master/specification/VRMC_vrm-1.0/meta.md) and does not translate a YAML license label into permission settings.

## Reproduce the checks

```sh
uv pip install -e '.[dev]'
RUN_BLENDER=1 python -m pytest -q -rs
python tools/benchmark_variants.py
```

The benchmark builds a base once outside the timer, then alternates five batches of 32 full CLI builds with five batches of 32 hair variants. It times process startup and file writes, checks all JSON fields and binary buffers against full builds, and reports the ratio of median batch times. This measures repeated color changes. The initial build and rendering are separate.

### Local benchmark

On this Apple Silicon Mac with Blender 5.3.1 and Python 3.12.14, the installed package produced 32 VRMs per batch. The five trials took 18.85–20.93 seconds for full rebuilds and 62–77 milliseconds for variants. The median times were 19.174 seconds and 65.5 milliseconds, a **293×** speedup for this workload. All 160 pairs matched. The baseline uses the working full build in this version of Hamr. The original checkout could not complete the sample build on this Mac.

## Tsubaki portrait on Apple Silicon

Run these commands from the checkout with the project environment active. The portrait is a separate generator. It leaves the default starter available.

```sh
hamr check-env
dir=output/tsubaki-review
hamr build examples/tsubaki.yaml --base portrait -o "$dir"
hamr build examples/tsubaki.yaml --base portrait -o "$dir" -f glb
hamr build examples/tsubaki.yaml --base portrait -o "$dir" -f vrm
blender -b --factory-startup "$dir/tsubaki.blend" --debug-cycles --python-exit-code 1 \
  -P tools/portrait_views.py -- "$dir" 1280 48 metal expressions --cycles-device METAL
python tools/benchmark_portrait.py output/tsubaki-benchmark --size 1280 --samples 48
```

Use a fresh benchmark folder for each run. If the Blender app is outside your shell path, replace `blender` with `/Applications/Blender.app/Contents/MacOS/Blender`. The portrait build chooses an available Metal GPU when it creates the studio scene. A Mac with no visible Metal device can still build the assets. The review and benchmark commands above require Metal. They fail when Cycles cannot find it. Running inside a sandbox can hide the GPU. In Blender's UI, check Cycles Render Devices in Preferences → System before using F12. Hamr never saves application preferences.

The first five review views are front, profile, three-quarter, close-up and a Cycles wireframe of the triangulated surface. The optional `expressions` argument adds eyes, blink, three mouth shapes, back and body. Files include separate render and PNG timings. The benchmark records one startup, build and Blender save, one warmup and five timed renders with fixed samples and seed. It checks the device logs for path tracing and denoising and compares a mirror operation on a mesh copy using both Python and NumPy, checking every coordinate. The mirror test measures data access and one operation only.

The portrait uses the height, skin color, eye size and iris color, root hair color and first outfit palette. The silhouette, hair guides, makeup and accessories are specific to Tsubaki. The painted cheeks, eyelids, iris and lips use vertex colors. The editable scene includes a Cycles hair shader and lighting. GLB and VRM carry the base colors and vertex paint in a neutral pose. Their lighting and fine hair texture will differ. Hands, costume and body weights are simplified. See [the makeup skill](../.agents/skills/hamr-face-makeup/SKILL.md) for the controls and review procedure.
