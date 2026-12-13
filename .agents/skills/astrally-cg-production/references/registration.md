# Reference registration and evidence

## Before fitting

- Keep the user’s brief, original file hashes, usage scope, measurements, revision, scale and viewing distance. Distinguish measured facts, author choices and unknown surfaces. A generated side view is a design hypothesis.
- For Nocturne, use the independent dimensioned orthographic plates generated from the design brief. A render of the candidate cannot supply its own target. Evaluate body diameter, seam height, lid dimensions and clasp placement separately. Preserve which coordinates belong to the closed pose.
- Set aside a view, a pose or a dimension before fitting. With only one source, a novel angle is a consistency check. It cannot confirm likeness to an unseen side. If a held-out result guides a repair, label it a development check thereafter and reserve fresh evidence if available. If none exists, report the missing independent test. Keep the original manifest and thresholds intact even when a view loses its independent status.
- Record per-check units, tolerance, input hash, witness view or frame and intended use. Derive limits from the brief, drawing precision and intended image scale. If no defensible threshold exists, report the measurement and uncertainty for review.

## Fit once and freeze

1. Match projection, sensor or orthographic scale, focal length, distance, pose, aspect, crop and image origin. Use identifiable stable landmarks, such as the table plane and center axis of the round casket. Reserve other landmarks for checking the fit. Record the world and screen coordinate conventions, including left/right.
2. Lock the reference transform and cameras across revisions. Render with the same framing, light, seed, color management, sample count and output size. A camera correction requires a new matched pair. Moving the camera separately for each model can hide a scale error.
3. Compare front, back, left, right, top and underside when all six views are relevant. Add an oblique view to expose thickness, overlap and foreshortening. For each angle, preserve the neutral silhouette, registered reference, contour overlay and finished image. Record which faces lack real references. Follow the portrait protocol for face work.
4. At delivery size, measure signed landmark offsets, local contour error and silhouette overlap per view. For pixel masks, intersection over union is the area of overlap divided by the area of their union. Two empty masks indicate invalid evidence. Exclude occluded regions explicitly. A good global overlap can hide a reversed clasp or a missing lash.

## Read the Nocturne plates

In the original brief, one Blender unit represents 100 mm. The closed body is 200 mm across, with the seam 80 mm above the table. The lid is 24 mm high. The 27 mm front boss is centered at 63.5 mm height. Compare these against the loaded brief before interpreting a revision.

Use the front view for fitting. Check right, rear, left, top and bottom separately as holdouts. All six plates describe the same design. They test unseen projections of that design, with no evidence of generalization to other products. The structural pass isolates the body, lid and boss. Inspect the decorative relief separately in the finished views.

In the overlay, coral indicates missing material, cyan excess, white aligned boundaries, violet conflicting part IDs and gold a correctly labeled boss. Check overlap, symmetric mean contour distance in pixels and centroid offset separately. Low front-view loss cannot excuse a failed individual limit.

## Recheck a reported error

From the checkout, use the existing job path and a sealed revision. For example, recompute the right outline and the lid separately. Inspect the corresponding `right-overlay.png`. If the full outline passes but the lid fails, inspect the seam, lid height and registration before touching the overall radius.

```sh
python -B - "$job" r01 right <<'CHECK'
from pathlib import Path
from sys import argv
from hamr.production.contours import compare
root, rev, view = Path(argv[1]), argv[2], argv[3]
ref = root / "plates" / f"{view}.png"
got = root / rev / f"{view}-mask.png"
print("outline", compare(ref, got))
print("lid", compare(ref, got, label=2))
CHECK
```

Use label 3 for the front boss. Skip labels absent from the target, including the lid on the bottom plate. Recompute on the original masks at their native resolution. The contact sheet is for inspection.

In one Nocturne draft, right-view silhouette overlap was 0.9693 against a 0.965 minimum. Lid overlap was only 0.8939 against 0.925. The measured lid radius was 90 mm against 100 mm. That independent measurement justified correcting the lid. Keep the right view out of the optimizer and recheck it after the repair. Read the current brief for applicable limits.

## Diagnose the residual

| Observation | First discriminating check |
| --- | --- |
| All landmarks shift together | Overlay the fixed origin and axis markers. Check crop, orientation and projection before changing the mesh. |
| Front aligns but profile fails | Compare measured depth, then thickness and offsets in an oblique view. |
| Outline passes but a seam disappears | Compare the matte pass to a grazing-light close-up. Check whether the physical gap exists and projects to a visible width. |
| Only the beauty render fails | Preserve geometry. Isolate material, illumination and compositing passes with the same camera. |
| Two references disagree | Check identity, pose and lens. Keep the primary view and document unresolved differences instead of averaging incompatible measurements. |

For a workflow comparison, start each candidate independently from the same permitted inputs, budget and camera specifications. Do not give one workflow the other’s finished asset. Preserve failures and the resources spent by both. Label a repair to an existing asset as a before/after study.
