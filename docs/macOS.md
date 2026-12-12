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

### Render the Tsubaki hair curves on Metal

Use [the groom example](../examples/tsubaki-groom.yaml) with the portrait base. The example requires Metal. If the device is unavailable the build reports an error. The steps below were tested with Blender 5.3.1 on Apple Silicon.

```sh
dir=output/tsubaki-groom
hamr build examples/tsubaki-groom.yaml --base portrait -o "$dir"
blender -b --factory-startup "$dir/tsubaki.blend" --debug-cycles --python-exit-code 1 \
  --python-expr "import sys,bpy; sys.path.insert(0,'src'); from hamr.scripts.cycles_device import configure; configure(bpy.context.scene,'metal')" \
  -o '//portrait-####' -F PNG -f 1 -- --cycles-device METAL
```

Check the Cycles log for `METAL_` on both the `Path tracing on` and `Denoising on` lines. The build selects the GPU for that Blender process. The render command selects it again when reopening the file. Neither command edits user preferences. Use the review command above with this directory for lower-sample square previews.

Set `hair.groom.preset` in the YAML to choose a level of detail.

| Preset | Editable guides | Rendered scalp strands | Samples |
| --- | ---: | ---: | ---: |
| cinematic | 1,500 | 120,000 | 512 |
| anime | 750 | 24,000 | 256 |
| realtime | Mesh | Mesh | 48 |

The first two presets keep the broad Tsubaki locks. The **Groom** collection adds separate curve objects for scalp guides, flyaways, baby hair, brows, lashes and peach fuzz. Anime also keeps the painted mesh lash fans. The hair material uses a Huang Principled Hair BSDF with the character's three hair colors as a tint. The example uses light pigmentation for silver hair. Adjust `melanin` toward 0.9 for dark hair. Both presets render 1920 × 1080 with AgX, adaptive sampling and 3D curves.

The [groom settings](../src/hamr/core/groom.py) go directly under `hair.groom`. Distances are in metres. For example, `root_radius: 0.00004` gives a 0.08 mm diameter. The default `flyaway_ratio` reserves 2,400 of the 120,000 hairs for the flyaway object. Geometry Nodes interpolates the remaining 117,600 within their own locks. The viewport generates 10% of the interpolated strands and keeps the separate objects visible. Edit the shape of guides in place. Rebuild from the spec to change guide or point counts. The eyelash roots sample the posed liner edges by vertex index, so preserve the portrait mesh topology when editing.

Set `dynamics: true` to enable the experimental Hair Dynamics modifier on scalp guides before interpolation, plus motion blur. This requires Blender's bundled dynamics assets. Mesh locks and flyaways retain their authored shapes. Set up shot-specific colliders and bake the simulation before rendering a sequence. The generator does not set up clothing collisions or bake a shot.

Omit `hair.groom` to keep the original portrait settings. GLB and VRM exports always use the lightweight mesh with tapered lashes, expression keys and vertex colors. Rebuild with `-f glb` or `-f vrm` from the same YAML. Edits made later in the Blender groom are not transferred to the mesh.
