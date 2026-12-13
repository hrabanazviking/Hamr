# Image observations for Hamr portraits

A vision-capable author inspects a permitted reference locally and supplies **one YAML mapping**. Hamr validates those observations and builds editable geometry without running a model or fetching images. A single drawing does not determine the back, depth or profile. Keep inferred choices in the settings and observed features in the evidence. No hidden geometry can be certified from this input.

The complete templates are [a reference interpretation](../examples/portrait-reference.yaml) and [an original asymmetrical bob](../examples/portrait-bob.yaml). Neither requires an image file at build time. The reference recipe is a private likeness study of Keqing from Genshin Impact. No reference artwork or game assets are embedded in it. Rights in the character remain with their owner.

## Authoring and generation

Ask the image analyst to identify the visible direction, side of each ornament, jaw width, chin height, eye opening, relative iris size, canthus slope, lash grouping, pigment placement, fringe, crown, length and separate locks. Return only fields supported below. Preserve a short observation for each source. Leave uncertain dimensions at defaults. Do not invent source IDs or label a guessed view as observed.

```yaml
name: Example
portrait:
  profile: general-v1
  references:
    - {source: sketch-01, view: front, evidence: Short dark bob with a lock on the subject's left.}
  unknown_views: [three-quarter, side, back, overhead]
  cut:
    fringe: blunt
    left_length: 1.17
    right_length: 0.8
    guides:
      - name: Side lock
        side: left
        points: [[3.8,-1.7,94,0.32], [4.9,-2.6,91,0.6], [4.3,-3.5,86,0.01]]
        depth: 0.55
        twist_deg: 24
        taper: 1.1
face:
  jaw: oval
  eyes: {shape: round, size: 1, iris_hex: "#699581"}
hair:
  style: bob
  length: medium
  color: {roots: "#241B2D", mid: "#382837", tips: "#593E4C"}
export: {format: blend}
```

```sh
# Run from the repository root.
mkdir -p output
astrally validate examples/portrait-reference.yaml
astrally --json build examples/portrait-reference.yaml --dry-run
out=$(mktemp -d "$PWD/output/portrait-check-XXXXXX")
astrally build examples/portrait-reference.yaml --base portrait -f blend --keep-temp -o "$out"
blender -b --factory-startup --disable-autoexec -t 2 --python-exit-code 1 "$out/keqing.blend" -P tools/portrait_orbit.py -- "$out/review" 384 5 az000 az045 az090 az180 eyes
```

The CLI selects the portrait base for general-v1 if omitted. Explicit other bases and exports are rejected. The dry run prints authoring data with defaults. The build expands engine settings into `.hamr_<name>_spec.json` with `--keep-temp` and includes the resolved JSON as a text block in the scene. Use the authoring YAML or Spec.to_yaml() for further builds. Raw engine payloads include internal keys.

## Strict general-v1 fields

Unknown fields, duplicate keys, unsupported values, malformed guides and nonfinite numbers are rejected. The parser is a subclass of SafeLoader. Reference text is inert. File access, scripts, expressions, prompts, external URLs and custom Blender commands have no execution path through this schema. Colors are quoted six-digit hex strings starting with #. The name is required and limited to 48 printable characters.

| Setting | Domain and effect |
|---|---|
| portrait.profile | Required general-v1 |
| portrait.references | Up to 8 mappings containing source (1–128 printable characters), view and evidence (1–360). Empty for an original design |
| portrait.unknown_views | Exactly the complement of observed views from front, three-quarter, side, back, overhead. Computed when absent |
| body | height_cm 100–250 and skin.base_hex |
| face.jaw | V-shape, round, square, heart or oval |
| face.eyes | shape round, almond, narrow, droopy or cat-tilt. size 0.83–1.18, iris_hex, makeup standard or rose, lashes standard or fans |
| portrait.proportions | chin_raise −0.5…1.35 height units, chin_width 0.72–1.28, cheek_width 0.9–1.1, eye_width 0.8–1.14, eye_height 0.72–1.55, eye_spacing 0.92–1.10, canthus_deg −8…8 added to shape slope, iris_scale 0.70–1.28 |
| portrait.lashes | density 0.35–1.8, taper exponent 0.5–2.4, direction 0.3–1.6 outward multiplier, length 0.45–1.4. Affects the graphic fans and optional fine curves. Both follow the lid during blink |
| portrait.makeup | liner 0.2–1.75 and liner_hex for the upper contour. shadow 0–1 and shadow_hex for the skin around the sampled eyelid. Rose blush and crease remain separately selectable |
| hair.style | Required bob, twin-tails, straight, long-straight, wavy or wild-curly |
| hair.length | short, medium, shoulder, shoulder-plus, long or very-long. Relative to the style. A long bob stays a bob |
| hair | volume, highlight_strength and bloom each 0–1. color.roots, mid, tips. fringe classic, swept, layered or woven adds progressively more temple detail. finish standard, directional or satin. The last two require layered or woven and allow bloom |
| hair.groom | Optional CPU anime curves. Required preset anime and device cpu when present. guide_count 64–3000, strand_count 100–150000 including flyaways with enough regular strands for all guides, points 16–64, seed 0–2147483647, samples 1–4096. Use the small example for review |
| portrait.cut | fringe parted, blunt or diagonal. left_length and right_length each 0.55–1.25. crown smooth or pointed-pair. accessory none, leaf-left or leaf-right. guides described below |
| portrait.outfit | tunic or high-collar. One optional clothing list item may specify primary_hex, accent_hex and trim_hex |
| export.format | Required blend |

## Spline coordinates

The cut can add 0–8 guides with unique printable names (up to 40 characters). Each uses 3–12 Catmull-Rom control points in standing-height percent. Each point contains X, Y, Z, radius. The subject faces −Y. Positive X is the subject's left. Z increases from the soles up. For side center use signed X from −18 to 18. For left, right or both use unsigned X from 0 to 18, mirrored automatically. Y is −10 to 24, Z is 35 to 105, radius is 0.003–2.5. Consecutive points must be at least 0.05 apart. The first point must lie in the ellipsoid centered on (0, 0.52, 92.8) with radii (5.3, 5.9, 7.1) and squared normalized distance ≤ 1.04. The tip radius is at most a quarter of peak radius.

Depth 0.15–1 sets section aspect. Twist_deg −135…135 rotates the transported section along its axis. Taper 0.35–3 shapes the falloff. YAML keys are lowercase. Edit the hidden Swept locks object in Blender to inspect control points and radii. Profiles, twists_deg and tapers are stored on its curve data. These are baked geometry and separate control records. Regenerate from YAML to propagate changes to the mesh, UVs and groom. Extreme combinations can intersect. A root inside the envelope does not guarantee collision-free styling.

## Fitting a visible contour

Use [the fitted study](../examples/portrait-detail.yaml) and [a second short cut](../examples/portrait-copper.yaml) as editable examples. Fitting is optional on `general-v1`. The original eye generator runs on each side omitted from `eye_fit`. An empty mapping **inside** a named side opts that eye into the layered generator with defaults. Omit `lock_fit` to keep the original guide graph. These controls are for `--base portrait -f blend`.

Measure a visible eye from inner to outer corner. Keep the source's left and right in subject coordinates. Record an upper and a lower contour separately, including the region where hair hides the lid. Mark unknown points as estimates in evidence. To compare two views, subtract the pupil midpoint, rotate the pupil line to horizontal and divide by the pupil distance. Use the same head scale for all renders. The resulting normalized observations help choose gains. They are not spline coordinates.

```yaml
# Inside portrait, alongside profile and proportions
eye_fit:
  left:
    upper: [0.84, 0.92, 1.09, 1.12, 1.0]
    lower: [0.86, 0.96, 1.15, 1.00, 0.87]
    tilt_deg: -1
    width: 0.96
    iris_x: -0.06
    iris_z: 0.11
    iris_width: 1.05
    iris_height: 1.09
    rim: 0.13
    facets: 0.7
    glints: [[-0.41, 0.29, 0.12, 0.15]]
    clusters: [[0.25, 0.39, 0.08, 0.4, 0.83], [0.72, 0.58, 0.13, 0.92, 0.73]]
cut:
  fringe: diagonal
  stroke_contrast: 0.28
  lock_fit:
    Arc 2:
      offsets: [[0.6, -0.36, 0, 0.1, 1.12], [1, -0.19, -0.12, -0.46, 0.96]]
      layer: 0.14
      roll_deg: 11
      ridge: 0.48
      tone: 1.03
      crest: -0.018
```

### portrait.eye_fit.left and .right

| Field | Meaning and valid range |
|---|---|
| upper, lower | Each has five gains 0.48–1.55 at t = −1, −0.5, 0, 0.5, 1 from tear duct to temple. Smooth interpolation multiplies each half-opening. The aperture still closes at both corners |
| width, tilt_deg | 0.85–1.12 times the existing eye width and −5…5° added to the existing tilt. The shadow, lash roots and blink seam use the fitted lid |
| iris_width, iris_height | 0.68–1.25 and 0.65–1.45. Ellipse radii are 0.477 eye half-width and 0.608 height units, multiplied by iris_scale and these gains. Clipped at the aperture |
| iris_x, iris_z | Offset from eye centre, −0.22…0.22 in eye half-widths toward the temple and −0.25…0.34 height units upward from Z = 92 |
| pupil_width, pupil_height | Faceted pupil half-extents in iris radii, 0.16–0.46 and 0.18–0.57 |
| rim, wash, facets, liner | Outer fractional rim 0.04–0.24, lower color wash and angular shading 0–1, liner multiplier 0.55–1.45. The iris hue still comes from face.eyes.iris_hex |
| glints | Up to 4 [x, z, horizontal radius, vertical radius] entries in iris radii. Positive x is head +X on **both** eyes so highlights share a light direction. Coordinates ±0.88, radii 0.02–0.26, centre distance plus maximum radius ≤ 1. An empty list omits corneal glints |
| clusters | Up to 12 graphic upper lash groups in increasing order, [t, length, radius, outward reach, lift]. Bounds −0.93…0.97, 0.08–0.82, 0.012–0.22, 0.1–1.3 and 0.14–1.18. Length and radius in height units. The other two are multipliers. Empty uses automatic grouping. Explicit entries fix the upper fan count while density still controls fine lashes and lower lashes. Lashes length, direction and taper still apply |

### portrait.cut.lock_fit

Use the exact editable curve name as a mapping key. Side 1 is left and −1 right. Available names come from the selected cut. The general generator rejects a name that is absent. There is no cross-style guessing.

| Available on | Guide names |
|---|---|
| diagonal, blunt or parted | Arc 0…5, Fringe 0…6 or Part {side}/0…2 respectively |
| All cuts | Frame {side}, Temple {side}/0…2, Back 0…6 for twin tails or 0…10 otherwise |
| hair.fringe | Edge {side} from swept, Accent {side} from layered, Loose {side} for woven |
| pointed-pair or twin-tails | Peak {side}/0…1 or Tail {side}/0…3 |
| Custom guide | Guide {name} {side}, with 0 for center |

Offsets are up to 10 increasing [u, dx, dy, dz, radius multiplier] values. Coordinate u runs from 0.05 to 1 in **control index fraction**. Multiply the guide index by 1/(point count − 1). Linear interpolation samples edits at existing control points before Catmull-Rom evaluation. The implicit root is [0,0,0,0,1]. The last edit holds to the end. Use actual guide point fractions for narrow details. For a different number of points, author a new guide. Signed displacements are head-space height units with dx ±6, dy ±3, dz ±4. Radius gain is 0.25–1.8. Keep a tapered tip and distinct points.

Layer ±1.25 lifts toward −Y away from the root, roll_deg ±90 adds section twist, tone 0.45–1.65 changes dye value, ridge ±1 raises a shoulder on one side of the section and crest ±0.15 shifts the reflection along the flow. The sibling cut field stroke_contrast 0–1 controls painted grooves and, on directional or satin finishes, striations. The sibling ribbon_light 0–1 mixes a wider scalloped highlight on those two finishes. Keep hair.highlight_strength positive to see it. Curves keep their own hair material. Inspect closed and turning eyes for occlusion. Bounds do not provide collision solving or dynamic hair motion.

## Migration

An unversioned `--base portrait` uses the general design with conventional Hamr fields and no character-specific accessories. That older format retains its permissive parser. Use general-v1 for checked AI instructions. Unsupported portrait styles fail at build time. Other bases keep their original defaults.

To retain the historical Tsubaki, Camellia, or Moonrelay portrait, add `portrait: {profile: tsubaki-v1}` to the old YAML and continue using `--base portrait`. The five shipped recipes include this selection. Character names never choose a profile. The legacy profile retains its original fixed silhouette, flower and costume and accepts no additional portrait controls.
