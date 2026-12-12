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
