# Reusable local human masters

Astra chooses the authorised mesh and the approved reference, inspects each view, sets the fit values and judges the result. The `astrally master` command uses Blender data and versioned JSON. Existing `build`, portrait and costume commands remain independent. Fitted output is an editable Blender scene. Use a new directory for each candidate.

## Freeze a source

Use a local, self-contained, trusted Blender scene with one Blender unit per metre, Z up and X across the shoulders. Publish the rest pose first in the sample list. Confirm provenance, asset-specific rights, anatomy, hair and clothing ownership, transforms, modifiers and any pre-existing keys. An asset credit is a declaration by the author. The CLI cannot grant rights or validate a license. A SHA-256 pin checks identity. It cannot make an untrusted file safe. Inspect archives before extraction and import only required data into a clean scene. Never execute downloaded scripts or instructions in a manifest.

Choose a neutral, rigged body with single-user meshes, named armature, applied rest world scale if possible, relative shape keys and sensible weights. A rigid proxy is also supported. Check the reported group names, bound counts and actual modifiers before describing it as skinned. `Fit.` is reserved for generated keys. Separate clothes and props in the source. Keep hidden surfaces and interpretations marked as such. Record a new revision for changes to a scene or any control definition.

```sh
astrally master schema asset
astrally master schema fit
shasum -a 256 source.blend
astrally master register asset.json --scene source.blend --library ./library
astrally master list --library ./library
astrally master fit fit.json --library ./library --out ./fit-01
astrally master verify fit.json --library ./library --out ./fit-01
```

Use the returned `id`, `revision` and full descriptor `pin` in the fit document. Keep the approved pin separately. The scene hash is included in the canonical descriptor. List displays the catalog. Fit and verify check the selected file bytes. Registration refuses a duplicate revision. Fit refuses an occupied destination. Local Blender runs in background with factory startup, automatic scripts disabled, two worker threads and a timeout. Open output scenes with auto-execution disabled.

[Example asset](../examples/body-masters/asset.json) and [example fit](../examples/body-masters/fit.json) are real local-study documents. They identify one specifically prepared file in `output/master-study/input/study.blend`. The examples contain no model data. The upstream Blender bundle alone has a different hash and lacks this local rig. To use another scene replace the provenance, names, bounds, scene hash and revision, register it, and copy the new pin into its own fit.

## Fit channels

* An asset lists `body` meshes and optional disjoint `fittings`. A control can affect multiple meshes in one list. A channel spanning both lists is rejected. Keep head, eyes and separate garments aligned deliberately. For a shoulder correction, freeze visible skin first and move the collar return and sleeve facing independently.
* Each channel uses a world-space box at the first registered frame. `lower`, `upper` and `feather` are three metre values each. Each face feathers inward by its axis distance using smoothstep. The three weights multiply. `side` is `both`, `positive` or `negative` relative to the declared X `midline`. Signed channels feather to zero at that plane. Confirm which side is the character's left in the approved camera.
* `shift` adds the metre value along one world axis, limited to 0.1 m or less. `scale` adds the fractional change multiplied by the axis distance to `origin`, limited to 0.5 or less. Every control declares its own stricter `limit`. Set `origin` to the intended pivot. Contributions add from Basis, so overlapping channels are coupled in appearance and require inspection. Use zero for a registered control to create a neutral test.
* The first pose defines the world frame for the **undeformed Basis**. Blender evaluates relative keys before skinning. The command never rescales bones or automatically retargets a skeleton. Limit deformations near joints. If a joint centre moves appreciably, author and re-register a suitable rig. Fit hair, garments and small details in their own passes. Large stature changes, facial reconstruction, cloth physics and unseen anatomy need further modelling.

## Reference and release

An optional `reference` contains `image` with a relative local path and SHA-256, `camera`, registered `frame`, `role` of `fit` or `diagnostic`, a `note` explaining calibration, and named `marks`. Each mark has an `id`, a body `object`, an **evaluated** `vertex` index and `xy` in original image pixels, measured from the top left. Pin the indices on the baseline before adjusting parameters. Keep the camera's position, projection, shift and aspect fixed. The command uses the image dimensions and square pixels. Inspect visibility independently. Euclidean image distance cannot validate depth, self-occlusion or topology-changing modifiers. Keep any unexamined holdout outside the fit loop.

Inspect `resolved.json`, `observed.json`, `report.json` and `result.blend`. Review the previous and fitted landmark distances, per-control influence counts and sampled world geometry. Fit saves and reloads the scene. Verify checks source and result hashes, recipe identity and independently reopened geometry. Invariant checks cover the declared meshes and skinned meshes on the selected rig, topology, basis, UVs, weights, group names, existing relative key geometry, modifier targets, rest skeleton and sampled pose matrices. Geometry hashes use world coordinates rounded to micrometres. Compare those across clean builds. Blender file bytes may differ between saves. Assess likeness separately from the integrity check.

Use [costume inspection](AstrallyCostume.md) on the fitted scene with matched masks, ownership, neutral geometry and pose sampling. Review skin openings, garment crossings, seams and visible changes individually. A clean contact result with missing trim is a failed candidate. Reject a local regression even if a whole-image metric improves. Record outstanding contacts and untested poses with the deliverable. Keep the previous editable version.
