# Sound cues for whole Blender objects

`python -m hamr.movie.props` renders a finished object, its complete hierarchy or a collection as a named entity. It calculates poses and sound events from the same description. A single mesh works. No part names, rig or model edits are required. Moving one entity's `start` changes that entity's visual timing and its cues together.

## Run locally

Run in the checkout with the Hamr Python environment active. Use a trusted local Blender scene, Blender on PATH or Hamr's `BLENDER_PATH`, and FFmpeg with libx264, AAC and ffprobe. Every output directory must be new.

```sh
source .venv/bin/activate
P=output/my-prop-test
python -m hamr.movie.props demo "$P"
python -m hamr.movie.props plan "$P/scene.json" --start 16 --count 1
python -m hamr.movie.props render "$P/scene.json" "$P/base"
python -m hamr.movie.props.check_demo "$P/base/master.mov"
python -m hamr.movie.props.check_demo "$P/base/preview.mp4"
python -m hamr.movie.props render "$P/scene.json" "$P/seek" --start 16 --count 5
```

The demo builds an editable `stage.blend`, a generated wood tap in `tap.wav` and the complete `scene.json`. Amber is one solid star mesh. Teal is one collection containing the entire bell. The renderer has no fixture-specific object names. The demo's stationary holds and pauses produce expected freeze and silence flags in Movie diagnostics.

For a controlled retime change only the first entity's `start` from 12 to 18.

```sh
python - "$P" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
scene = json.loads((p / "scene.json").read_text())
scene["entities"][0]["start"] += 6
with (p / "shifted.json").open("x") as f:
    json.dump(scene, f, indent=2)
PY
python -m hamr.movie.props render "$P/shifted.json" "$P/shifted"
python -m hamr.movie.props.check_demo "$P/shifted/master.mov"
```

The first halfway crossing moves from frame 16 to 22, and the first PCM strike moves from sample 32,000 to 44,000. The bell keeps its original timing. Frame and sample indices start at zero. The demo checks use the PCM master for exact samples because AAC compression can introduce pre-echo.

## Use an existing prop

Place this JSON beside your own `studio.blend` and `click.wav`. Supply an active camera, visible local object named `Case`, and suitable lighting in the scene. Run `python -m hamr.movie.props render /path/to/scene.json /path/to/new-take`. Skip the demo generator for your own scenes.

```json
{
  "version": 1, "blend": "studio.blend",
  "width": 640, "height": 360, "fps": 24, "rate": 48000, "frames": 72,
  "entities": [{
    "id": "case", "kind": "object", "name": "Case", "start": 12,
    "keys": [
      {"frame": 0, "offset": [0, 0, 0]},
      {"frame": 24, "offset": [0.8, 0, 0]}
    ],
    "markers": [{"frame": 24, "type": "contact", "name": "dock"}],
    "cues": [
      {"id": "move", "when": {"type": "motion_start"}, "sound": "tap", "gain_db": -12},
      {"id": "pass", "when": {"type": "distance", "meters": 0.4}, "sound": "bell"},
      {"id": "lock", "when": {"type": "contact", "name": "dock"},
       "sound": "click.wav", "gain_db": -6, "offset_samples": 0}
    ]
  }]
}
```

For a collection use `"kind": "collection"` and its Blender collection name. Supply more entries in `entities` for independent objects. IDs start with a lower-case letter and use up to 64 lower-case letters, digits, underscores or hyphens. The Blender name is separate and case sensitive. Asset paths are relative to the JSON and must resolve inside its folder. Only open trusted Blender projects. Disabling Blender script auto-execution does not sandbox a scene's external resources.

### What drives a sound

| `when.type` | Trigger |
| --- | --- |
| `motion_start` | First key of a run of moving segments. |
| `motion_stop` | Last moving key before a hold or the end of the track. |
| `distance` | First crossing of positive cumulative path length `meters`, optionally repeated after each additional positive `every` metres. Direction reversals add distance. Holds add none. |
| `state`, `contact` | A supplied marker with the same type and name. For example a state marker called `open` can cue a latch. |

Keys and markers use local integer frames relative to `start`. Keys begin at local frame zero with zero offset and increase strictly. Each key is an absolute XYZ translation in metres relative to the saved pose. Between keys the fraction of the straight segment traveled is `u²(3 − 2u)`. Before the track the original pose holds, and after it the last pose holds. With no keys the object stays still and may still carry explicit markers. Contacts and state changes require supplied times. Hamr does not infer impacts or open states from mesh geometry.

`sound` accepts a mono PCM16 WAV at the scene rate or the original synthesized voices `tap` and `bell`. Set `gain_db` from −60 to 0 and signed integer `offset_samples` for alignment. Defaults are zero. The floating-point sum saturates to signed PCM16 once. It preserves leading silence in a supplied file. Avoid overloading the mix with coincident loud sounds.

The compiler inverts the interpolation for distance crossings, including subframe times. Sample positions are the floor of the absolute frame time times `rate / fps`, followed by the signed sample offset. Integer boundaries use integer arithmetic. Numerical inversion within 0.0000001 sample of an integer snaps to that sample. A trigger at the scene end is excluded. An offset moving a valid cue outside the movie is rejected. A slice owns onsets in the half-open interval from its first sample through the sample preceding its end. Earlier overlapping tails are mixed using their original phase and gain. No accumulated frame counter is needed for a seek.

## Outputs and limits

* `plan` reads the JSON and emits absolute poses and onsets. `render` also validates assets and resolves names in Blender. It never saves the source scene. Blender frame 1 corresponds to movie frame 0.
* Each object target includes its descendants. Each collection includes nested objects. A translation is applied once to each root. The adapter rejects overlapping targets, split hierarchies, attached lights or cameras, linked objects, object animation and constraints. Supply visible, static props with a stable camera and deterministic materials. There is no visibility, collision or physics inference, rotation track, or extraction of existing animation curves.
* CPU Cycles renders numbered PNGs. Use even dimensions of 16–4096 pixels, `samples` of 1–128 per pixel, 1–60 integer fps, 8–96 kHz, at most 3,600 frames, 120 seconds and 10,000 triggers. The full duration must end on an integer sample. The smoke test used four CPU threads. Reproducibility is checked within the same toolchain.
* `timeline.json` records inputs, sampling boundaries, poses and events. `report.json` records decoded timing and checksums. `shot.mov` is a silent Movie-compatible H.264 clip. `effects.wav` is an aligned standalone master or effect stem. Hamr Movie's WAV validator, assembler and decoded verifier check `master.mov`. `preview.mp4` is a compressed viewing copy. A slice lasting a fractional number of samples keeps the silent clip and exact PCM interval separately.
* This is a local shot producer under `hamr.movie.props`. When integrating into a larger edit, use `shot.mov` as the silent source and align the WAV on the project master clock. The producer does not approve a take or edit an existing project.

## Regression checks

```sh
HAMR_RENDER_PROPS=1 python -m pytest -q tests/test_prop_events.py tests/test_props_mixer.py tests/test_props_workflow.py tests/test_movie_audio.py tests/test_movie_media.py
```

The opt-in integration test creates both takes and a stationary control retaining all cue bindings, re-renders three slices and compares decoded RGB and PCM. It also deliberately combines the shifted picture and original sound. Movie stream checks can accept that valid container. The independent demonstration checker must reject it.

`check_demo` is specific to the supplied five-second stage. It checks presentation timestamps, tracks the two silhouettes, detects strikes above 1,600 PCM units separated by at least 20 ms of quiet, and checks the dominant tone in the first 50 ms. It accepts eight matching events within 96 samples of the measured visual frames. It reads no cue list. For unrelated props, choose observable actions and sound measurements appropriate to those assets.
