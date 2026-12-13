# Compare a local character on native Metal and Cycles Metal

Use this diagnostic when the question concerns a character preview. Choose one approved local Blender asset, preserve the original, and register front and alternative views before starting. The default build process is unchanged.

## Run

Use an environment with GPU access, Blender with Cycles Metal, Apple clang and the installed Astrally CLI. Inspect the GPU probe first. A successful MPS impulse proves device access only. The character renderer uses Metal rasterization and a depth target. It does not call MPS or a CPU image renderer.

```sh
astrally direct probe
astrally direct character export take-01 --scene actor.blend --recipe shots.json
astrally direct character metal take-01
astrally direct character cycles take-01
astrally direct character verify take-01
```

The export directory and each backend subdirectory must be new. Retain job.json, geometry.json, lock.json and the .bin files. Missing or stale data invalidates verification. Keep the approved input in place. Changing the scene, motion, camera, colour treatment, source or sampling calls for a fresh take. These local hashes detect accidental substitutions. They do not authenticate an untrusted author.

## Recipe

Supply the SHA-256 of the local .blend and exact object, bone and relative key names. This example is schematic. The full tested study uses output/character-metal-r21/paired.json.

```json
{
  "version": "astrally.character/1",
  "source_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "rig": "Armature", "bone": "head", "face": "Portrait",
  "keys": ["blinkLeft", "blinkRight"], "fps": 24,
  "shots": [{
    "frame": 1, "width": 640, "height": 512, "center": [0, 0, 1.5],
    "span": 0.32, "angle": 0, "head": 0, "blink": 0, "ids": true
  }]
}
```

Each row selects the original timeline frame and overrides a head bone and two blink keys in memory. Keys use 0–1. Head is a signed world-Z rotation in degrees about the bone origin. A horizontal-fit orthographic camera sits four scene units from center. Span sets horizontal width, angle sets azimuth from −Y toward +X. Use metres, square pixels, a matching integral frame rate and even dimensions 64–2048. Limit to 48 frames or 24 million pixels total. Background and light stay fixed. No rig or project file is saved.

## Supported scope

- Use a trusted local rig without linked libraries or instances. Blender loads it in factory mode with auto-execution off. Realize instances and ensure intended render objects are visible in the dependency graph. The export uses evaluated viewport meshes and open, single-material Hair Curves with per-point radius. Unsupported visible geometry fails. Render-only modifiers, interpolated render-density hair, textures, UV node trees, dynamic simulation caches and other rigs need independent checks.
- All source mesh triangles, retained corner normals, slot IDs and diffuse colour multiplied by the optional POINT Paint attribute go to both backends. Hair and lashes become matching four-sided tubes. The export uses the evaluated guide points and straight segments. Check blade rotation, taper, subpixel coverage and root clipping. A cutaway or different tessellation cannot serve as the paired score.
- Both consumers apply the same wrapped diffuse response in linear colour with a standard sRGB display. Native uses four coverage samples and a hardware depth test. Cycles traces four samples with a box filter into an emission graph and a constant world. No production lighting, shadows, BSDFs, denoiser or bloom is evaluated in this control. IDs use a separate single sample. A channel value of zero is background. Subtract 32 to index the palette.
- The frame manifest includes pose and camera matrices, timestamps by frame/fps, per-object position hashes, material counts and optional eyelash diagnostics for compatible portrait layers. The BVH overlap count is a number of triangle pairs. It cannot determine visibility, depth or a universal pass. Confirm actual motion and decoded output visually.
- Compare timing.json wall times including preflight, load, native compilation, I/O, optional ID passes and verification. Report export once separately. GPU command timings, Blender render-call timings and CLI wall time cover different work. Compare matching intervals. Rebuilding a Cycles mesh from a stream has different overhead from drawing an already-open rig.
- Inspect the original production shader and lights separately. Neither a successful receipt nor geometric agreement between two views of the same asset proves resemblance to the intended character. Verify never grants artistic release.
