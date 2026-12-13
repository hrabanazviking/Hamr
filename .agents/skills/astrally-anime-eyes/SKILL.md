---
name: astrally-anime-eyes
description: Use for anime eye design in Astrally, tracing artwork, eyelid and iris fitting, eyelash silhouettes, mascara and liner, matching asymmetric eyes, debugging blinks and selecting measured T-series eye templates for Blender portraits or native Metal studies. Covers アニメの目, まつ毛, アイライン, 目頭, 目尻 and 下まつ毛.
---

# Astrally anime eyes

Use [the eye atlas and build contract](../../../docs/AnimeEyes.md). Preserve the existing actor, camera, expression and working outputs. Use Astra's own visual review and local geometry. Keep the reference off the rendered surface.

## Choose evidence

1. Pin the reference page or authorized local file, original dimensions, hash and exact crop. Label subject left and right separately. Subject left appears on screen right in an unmirrored frontal portrait. Identify mirrored art before inferring side.
2. Trace each clear eye from nose to temple. Mark both corners, upper opening, outer edge of upper ink, lower opening, visible iris arc, pupil, reflections, lower line segments and distinct lash roots and tips. Use at least five interior samples plus both endpoints. Add stations at extrema, crossings and kinks. Preserve an untouched angle when available.
3. Distinguish visible, inferred and occluded sections. Count visible **groups** separately from a thin line, iris edge, cheek dot, fringe or compression artifact. Record discrete lower hairs as observed, absent with adequate evidence, obscured, or unresolved. Preserve an intentional clean edge. Do not add a fixed fibre count.
4. Normalize x from nasal 0 to temporal 1. Keep the slope of the projected corner axis and vertical residual of each contour separately. Head roll and expression affect that slope. Compare axes after camera registration. Mark foreshortening and hair occlusion, avoid fabricating the missing side.

## Model and revise

- Run `astrally eyes list`, inspect likely shapes in [the rendered atlas](../../../docs/assets/eyes-v1.png), and use `astrally eyes show T19` to check context and confidence. Select by the measured opening and lash structure.
- Shape upper and lower paths independently. Place a fine nasal stroke, vary the thick upper silhouette toward the temporal corner, and continue its arc into a tapered wing where visible. Fit pointed clusters with individual roots, lengths and directions. Retain thin or descending outer exits when observed. Use an ellipse only as a diagnostic negative.
- Adjust iris size, visible cut-off and gaze under the moving lids. Distinguish a broad dark top from the pupil and the liner. Check bright areas at closure. Use the sampled fit for its supported channels. For a custom pigment map use [editable portrait layers](../../../docs/PortraitLayers.md) on that side or author a new measured sample. Avoid combining conflicting schemas.
- Use `astrally eyes build fresh-study --left T19 --right T37 --blender` to test a matched bilateral case. A mirror is a starting pose. Reassess gaze, hair overlap, canthus height and light direction on each side. Attach the selected IDs in the actor's `portrait.eye_fit` and run `astrally validate` and `astrally build --base portrait -f blend`. Keep edits confined to intended parts.

## Review the actual result

Open the saved file, check the chosen IDs and evaluate open, partial and closed blinks. Inspect at original delivery size and magnified. Compare a fixed crop with a registered trace overlay, then repeat in an oblique view for the production shot. Follow an upper cluster and the lowest lash through motion. Check upper ink continuity, corner connection, iris bleed, detached roots, opposite-eye gaze, hair penetration and asymmetric glints. A midpoint corrector must peak at half closure. Check the decoded sequence when delivering motion.

Record local silhouette, stroke thickness, lower group placement and blink visibility separately. Preserve failed attempts. Repair the worst mismatch and re-render the same framing. Keep fit error, different-view evidence, technical reproducibility and visual approval separate. Report gaps where a source is too small or hidden.
