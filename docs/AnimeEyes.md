# Anime eye templates for Astrally

The T series records 37 eye studies from 36 female characters in eight TV anime. The same character supplied both T19 and T37. These are measured starting shapes for fitting an actor. No artwork, pixel textures or character meshes are packaged with the data.

[Open the rendered index](assets/eyes-v1.png) · [Production skill](../.agents/skills/astrally-anime-eyes/SKILL.md) · [Per-eye evidence](../src/hamr/eyes/data/observations.v1.json) · [Reusable numeric shapes](../src/hamr/eyes/data/templates.v1.json)

## Use a template

```sh
astrally eyes list
astrally eyes show T19
astrally eyes atlas eyes.png
astrally eyes atlas eyes-half.png --blink 0.5
astrally eyes build paired-study --left T19 --right T37 --blender
astrally direct render paired-study/metal.json take-metal --backend metal
astrally direct check-render take-metal
astrally direct render paired-study/blender.json take-blender --backend blender
astrally direct check-render take-blender
```

Use fresh destinations. L and R refer to the character's own sides. In a frontal, unmirrored shot, their left is on screen right. The sheet turns all crops nasal-left for comparison and uses one palette. T19 and T37 were traced independently on the left and right of 古賀朋絵. Other bilateral uses of one ID are mirrored starts. On a turned face the gaze, reflection and occlusion often need separate corrections.

`eyes build` makes a pinned intent and a native pose sequence. Add `--blender` to generate an editable `eyes.blend` with vertex groups and shape keys plus a second recipe. Set `--blink 0 .5 1 .5 0` for custom weights, up to 48 frames. The default has nine frames at 12 fps with short open holds. Both routes use the same curved relief and flat pigments to inspect structure. Their playback is a frontal study. The reference pin identifies the selected intent. Use [authored shot requirements](AuthoredShots.md) before rendering. A GPU comparison here tests transport of the same design.

## Attach to a real portrait

For an existing `general-v1` character, replace only the intended side entries under `portrait.eye_fit`. Keep the rest of the actor. A side with a template accepts only the fields below. Standard [custom fit fields](PortraitLayers.md) still work independently on the opposite side. Named legacy profiles retain their own eyes.

```yaml
portrait:
  profile: general-v1
  eye_fit:
    left: {template: T19, width: 1, tilt_deg: 0, aperture: 1, slope_mix: 0.35}
    right: {template: T37, liner: 1, flare: 1, iris_shift: 0, upper_length: 1, lower_length: 1}
```

```sh
astrally validate actor.yaml
astrally build actor.yaml --base portrait -f blend -o fresh-actor
```

| Fit channel | Range | Effect |
| --- | --- | --- |
| width | 0.85 to 1.12 | Half-span multiplier on the actor |
| tilt_deg | −5 to 5 | Angle added to the actor's eye axis |
| slope_mix | 0 to 1 | Portion of projected corner slope retained. Default 0.35 damps head roll |
| aperture | 0.68 to 1.26 | Vertical scale, including iris and marks |
| iris_shift | −0.22 to 0.22 | Gaze shift in spans, positive toward this eye's temple |
| liner | 0.5 to 1.6 | Upper brush thickness |
| flare | 0 to 1.5 | Outer arc bow where measured |
| upper_length and lower_length | 0 to 1.45 | Scale sampled clusters independently. Zero suppresses that row |

The sampled side uses the actor's iris and liner colours, eye size, shape scale, spacing, tilt and lid shading. Its own brush, iris ratios, clusters and clipping replace the procedural stroke layout, generic iris scaling and random lash fibres for that side. Density, taper and other generic fibre controls have no effect on those clusters. The hair groom and brows remain separate. Inspect vertex groups named `Atlas.left.*` and `Atlas.right.*`. Animate the existing `blinkLeft` and `blinkRight` keys. Driven `atlasHalfLeft` and `atlasHalfRight` correct iris clipping and lash positions between neutral and closure. Intermediate weights interpolate these three geometries. Verify shot-specific motion. The sampled portrait route requires Blender output.

## Read and extend the observations

The observations file indexes source studies by source key and joins each with one template ID. Each record gives the official page and image URL, both byte digests, subject, title, side, dimensions, crop, confidence and caveats. Original coordinates are top-left pixel-edge units, X right and Y down. Crops use left, top, right and bottom. The seven manually selected opening stations include both corners. Projected corners are approximate on disconnected or hidden lines. Native horizontal eye spans range from 19.7 to 55.6 pixels. Extra serialized digits preserve coordinate conversion only.

With nasal point `N`, temporal point `T` and `W = abs(T.x - N.x)`, set `u = (x - N.x) / (T.x - N.x)` and `v = (y - N.y) / W`. The slope is `(T.y - N.y) / W`. Store upper and lower residuals `v - slope * u` at sixths of the span, then use shape-preserving cubic interpolation. Brush widths use W. The terminal cubic adjusts the outer ink edge using the estimated transverse bow. Each lash group uses a root fraction, signed outward and downward displacements, and a base width. Source cluster anchors are percentages and the next three fields are pixels. Templates use normalized fractions and spans throughout. An optional underline stores its start and end fractions and width. The estimated iris is a centre and two radii in local coordinates. Only the visible section survives occlusion. Pupil, glints, pigment layers, shade, hidden arcs and depth are authored suggestions.

18 eyes contain discernible lower marks, 17 are unresolved and two are obscured. The data supports confirmed absence separately. No image in this sample justified that conclusion with confidence. The 20 medium and 17 low confidence records preserve image and pose limitations. No unknown stroke has a forced substitute.

| Source | IDs | People |
| --- | --- | ---: |
| [リコリス・リコイル](https://lycoris-recoil.com/character/) | T01–02 | 2 |
| [ぼっち・ざ・ろっく！](https://bocchi.rocks/tv/character/) | T03–06 | 4 |
| [五等分の花嫁∬](https://www.tbs.co.jp/anime/5hanayome/2nd/character/) | T07–11 | 5 |
| [ゆるキャン△ SEASON３](https://yurucamp.jp/third/character/) | T12–17 | 6 |
| [青春ブタ野郎はバニーガール先輩の夢を見ない](https://ao-buta.com/tv/character/) | T18–22, T37 | 5 |
| [Re:ゼロから始める異世界生活](https://re-zero-anime.jp/tv/character/) | T23–29 | 7 |
| [８６―エイティシックス―](https://anime-86.com/character/first-half/) | T30–32 | 3 |
| [かぐや様は告らせたい](https://kaguya.love/character/) | T33–36 | 4 |

When extending the atlas, use new versioned IDs, preserve source and inferred marks separately, reproject onto the original crop for review, then regenerate the sheet and run `RUN_BLENDER=1 pytest tests/test_eye_atlas.py`. Keep licensed source artwork out of the package. The sheet is rendered from numeric curves. A close match to the training view alone cannot establish likeness from a different angle.
