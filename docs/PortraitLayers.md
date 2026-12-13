# Editable eyes and individual hair locks

The controls below belong to the `general-v1` portrait base. The complete data examples are [portrait-layers.yaml](../examples/portrait-layers.yaml) and [portrait-layers-copper.yaml](../examples/portrait-layers-copper.yaml). The first uses a reference study. The second is an original bob with different lids, iris colours, makeup and side lengths. The loader consumes typed YAML. The provenance fields describe observations and unknown angles. Hamr does not fetch, analyse or project those images.

```sh
hamr validate examples/portrait-layers.yaml
hamr build examples/portrait-layers.yaml --base portrait -f blend --keep-temp -o output/layer-study
```

## Authoring an eye

Each actor side in `portrait.eye_fit` has independent settings. Left means the actor's left, on the viewer's right in a frontal portrait. Begin with the five upper and lower gains and the iris radii. Fit the open eye before fitting motion. All new controls are optional. The default brush and panel lists are empty.

| Field | Meaning and bounds |
| --- | --- |
| `inner_lift`, `outer_lift` | Vertical offsets of the two canthi in percentage points of body height, −0.29 to 0.29. Tapered to zero at the centre. The blink seam uses the same offsets. |
| `brush` | Seven liner widths from nose to temple, each 0.01–0.44 in the same units. The eye and makeup liner gains still apply. Enables a folded lid line and curved ribbons anchored inside the liner. |
| `clusters` with a brush | Up to 12 ordered rows of anchor, length, half width, outward reach and vertical lift. Anchor −0.93 to 0.97, length 0.08–0.82, half width 0.012–0.22, reach 0.1–1.3 and lift 0.14–1.18. An empty list omits the graphic fans. Fine groom fibres are separate. |
| `pupil_slant` | Shear of the pupil in the frontal image plane from −0.55 to 0.55. |
| `panels` | Up to ten separately selectable painted surfaces. See the example below. |
| `travel` | Maximum opening adjustment in percentage points, 0–0.42. A positive value builds editable expression shape keys and a half-blink correction for that eye. |

Example fragment under one eye follows. Remove the standard dot with `glints: []` when using a custom reflection.

```yaml
brush: [0.018, 0.06, 0.12, 0.15, 0.19, 0.17, 0.11]
clusters: [[0.2, 0.49, 0.09, 0.67, 0.85], [0.59, 0.49, 0.1, 0.94, 0.61]]
glints: []
travel: 0.32
panels:
  - name: Lagoon
    role: pigment
    color: '#59BCAF'
    shadow: 0.46
    sections: [[-0.74, -0.44, -0.12], [0, -0.86, -0.27], [0.68, -0.5, -0.1]]
  - name: Key
    role: light
    color: '#FFF9EF'
    sections: [[-0.78, 0.2, 0.27], [-0.7, 0.17, 0.44], [-0.52, 0.29, 0.37]]
```

Panel names start with an ASCII letter and are unique within the eye. Up to 24 letters, digits, spaces, hyphens and underscores are allowed. Use 3–12 rows of [x, bottom, top] in the unit iris disk, ordered by strictly increasing x. Both ends must be in the disk. Positive x points to screen right when facing the actor. Upper sections darken with `shadow` (0–0.95). The role controls physical depth. Pigments underlie the pupil. Lights are painted corneal marks fixed to the eye. Later panels within a role sit closer to the viewer. The material and selection group share a name such as `light.left.Key`. They clip to the fitted lids. These shapes approximate illustrated reflections and will not track a moving light.

Keyframe `Lid.left` and `Lid.right` on the portrait mesh from −1 (soft) to +1 (alert). Use the existing `blinkLeft` and `blinkRight` shape keys for closure. Simple Blender drivers fade the expression on the approach to half blink, use a resampled intermediate shape and give closure priority. No custom driver functions are required. At extreme angles inspect the overlap of eyelid and iris manually. The correction interpolates between sampled states.

`portrait.proportions.neck_follow` is optional, 0–1. It transfers a smooth share of neck weights near the jaw to the head bone. Zero keeps the previous rig. Full follow is helpful for deep head rolls.

## Replacing a single lock

Use an exact name from the cut's guide inventory in `portrait.cut.lock_fit`. Replace that lock with an absolute path or edit it with relative offsets. Supplying both is invalid.

```yaml
lock_fit:
  Arc 2:
    path: [[0.21, -0.6, 98.8, 0.19], [-0.6, -2.74, 98.77, 0.83],
           [-1.4, -5.1, 95.8, 0.95], [-2.2, -5.2, 93.3, 0.35],
           [-2.46, -5.07, 92.42, 0.008]]
    depth: 0.31
    roll_deg: -7
```

Use 3–12 [x, y, z, radius] controls in body height percentages, signed x, negative y toward the face and positive z upward. The root must be within the head envelope and the tip radius no greater than one quarter of the maximum. Absolute paths replace length and side transformations for that lock. The existing `layer` displacement then moves the lock along depth with the root pinned. `depth` changes the cross section ratio from 0.12 to 1, or 0 for the underlying cut. Adjust `roll_deg`, `tone`, `ridge` and `crest` after fitting the silhouette. Both the swept volume and groom receive the replacement path.

For direct Blender editing select `Lock.Arc 2` on the mesh or inspect the hidden `Swept locks` curves. `Ink.left.0` selects a graphic lash. The saved curves and swept meshes are baked separately. A change to a curve after build will not regenerate the mesh or groom automatically. Rebuild the YAML to keep them linked. Save manual edits separately.

## Checks

`hamr.core.portrait_qa` supplies nearest visible edge distances in the trace coordinate system, small signed coverage windows, and ordered ray depth tests. Register each pose once to an earlier baseline. Keep that mapping fixed. Missing or disjoint depth samples cannot confirm an ordering. Review the second direction and occluded regions separately. A small nearest distance can coexist with the loss of an entire spike. Check individual marked regions and corresponding mesh selections as well.

The integration tests in `tests/test_portrait_layers.py` use `RUN_BLENDER=1` and optionally `HAMR_CLI`. Verified output scope is editable Blender portraits. Independent root attachment checks apply to the anime groom. Driver behaviour, curve preservation and material parity in other export formats remain unverified.
