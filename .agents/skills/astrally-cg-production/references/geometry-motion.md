# Geometry, clearance and motion

## Inspect the saved asset

Reopen the intended asset in a clean headless session with a trusted loader. Record tool version, source hash and any missing resources. Inspect evaluated geometry after modifiers at the pose being tested. Compare world units, transforms and extents against the locked measurements. Check degenerate faces, flipped normals, open seams, accidental duplicate surfaces and unsupported loose parts. Record intentional openings or layered surfaces per object. Wireframe and matte views help separate shading artifacts from shape defects.

## Nocturne coverage

The saved-scene audit inspects the body, lid and boss for topology defects. The hinge rotates around the rear X axis. Check the 96° travel over Blender frames 1–60 at 24 fps, including the endpoint holds. Compare the pivot and relative transform against their rest values. The clearance proxy subtracts the body top from the lowest transformed lid vertex at each sampled frame. The original floor of −0.005 Blender units allows a 0.5 mm vertical tolerance. A pass can therefore include a slightly negative gap. This cannot certify hinge barrels, ornament collisions or subframe contact. Inspect those separately when required.

## Casket and other articulated props

- Identify the stationary body, moving lid, hinge pivot and axis, clasp, inner lining and required contact faces. A rigid hinge can be driven directly. An armature check may be N/A while joint travel and clearance remain required.
- Measure the closed seam and the open angle. Track a point on the hinge axis and a point on the lip. The former should stay fixed in body coordinates. The latter should maintain its radius about the axis. A drifting radius suggests scale, parenting or pivot error.
- Inspect closed, first lift, intermediate travel, maximum opening, reversal and settling where present. Sweep evaluated geometry across the intended range. Refine sampling around the smallest gap and fastest move. Exclude only documented contact pairs. Distinguish a broad-phase bounds overlap from actual surface intersection and from insufficient positive clearance.
- Record the closest pair, sample time, minimum distance, unit, method and threshold. A sparse sample can miss a collision between frames. Report its coverage. If a required surface check is unavailable, keep that check unverified even when the movie looks clean.
- For an intentional sound cue, compare a decoded action frame and waveform onset on the same clock. A marker alone cannot prove visible contact. [Prop Sync](../../../../docs/PropSync.md) handles whole-entity translation and audio events. Its demo does not establish hinged rotation or collision detection.

## Characters and cloth

Use the [portrait controls](../../../../docs/PortraitInstructions.md) for supported editable observations. The project’s [character workflow](../../blender-character-workflow/SKILL.md) and [makeup guidance](../../hamr-face-makeup/SKILL.md) cover specialized repairs. Preserve the user’s authorized inputs and requested scope.

- Match the face and skull in front, profile and three-quarter matte views before restoring hair. At a matched pose inspect eye contours, chin depth, asymmetry, gaze and hairline. Keep the person’s left/right consistent. A face or garment fit still needs human review.
- For deforming assets, inspect bone hierarchy, bind pose, weight sums, unweighted vertices and extreme joints. Inspect evaluated eyelids through an open–closed–open blink, hair roots through a turn and stop, and garment contact in flexion. Recheck the exported rig in the intended viewer if that is the deliverable.
- For cloth, inspect seam continuity, thickness, pinned boundaries, drape direction, stretch and body clearance under motion. Isolate the neutral fit before changing collision margins or solver settings. Record the cache and time range for simulated cloth. A static lining can be assessed as a material. It carries no evidence of cloth dynamics.
- For Hamr Movie portraits run `python -m hamr.movie checklist portrait_motion`. Keep the matched matte/finish controls, one isolated lighting or scale variant, rebuilding evidence and moving frames required by [Movie review](../../../../docs/MovieWorkflow.md). A prop turntable cannot establish face identity or deformation quality.
