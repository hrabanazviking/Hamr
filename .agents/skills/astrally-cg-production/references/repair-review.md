# Decisions and review

## Read Nocturne’s repair decision

- In `rNN/report.json`, read the failed predicates first. In `audit.json`, check the camera matrices, evaluated solids and pose samples. Inspect `views.png` for appearance and `overlays.png` for registration. The full-resolution mask and overlay for a failed right view are `right-mask.png` and `right-overlay.png` beside the report.
- Fit loss is a lower-is-better diagnostic of the front silhouette, lid and boss. The solver changes failed radii from the independently specified and measured values. It never optimizes against holdout masks. A holdout-only defect can block the run even when every radius passes. Distinguish a camera issue from a profile issue before proposing any change.
- A new failed predicate vetoes automatic progress. A strict subset of failed checks is progress. With exactly the same failures, fit loss must decrease by more than 0.00001. Check the budget in `brief.json`. Nocturne starts with a maximum of five rounds and may stop earlier. Honor an immediate `nonprogress`, `regression` or `budget_exhausted` stop. The two-attempt diagnosis rule below applies to manual repairs only.
- Example — if the body silhouette passes and the boss fails, compare its label-3 mask and center offset against the reference. Resize only if its measured radius failed. A displaced boss with the correct radius needs placement work beyond a radius-only edit. Preserve the evidence and report that distinction.

## Choose the next executable action

- Status describes sealed revisions. If a staging folder remains, check the active job before launching another renderer. It can still report `unrendered` during the first capture. For an idle, newly initialized job, build from the frozen brief. The first round has no evidence to verify yet. For an intentional `run "$job" --one` pause with `repair`, inspect the result and resume at the last sealed boundary.
- On `manual_diagnosis_required`, preserve the run output and identify the predicate no available radius control can resolve. Running an unchanged job cannot add that capability. If the underlying renderer needs a code change, make a separately authorized revision and use a fresh matched test, preserving the old chain and budget record.
- When a draft passes its technical checks, inspect the details and finish in the six beauty views. If there is a visible problem the atelier treatment could address and budget remains, set `finding` to the observed defect and its view (at least 16 characters). Run `python -m hamr.production polish "$job" --note "$finding"` once. Compare the new evidence against the draft and recheck all vetoes. This spends a round and changes the authored finish preset. It cannot infer an arbitrary material correction from the text.
- Use `finish` for the latest passing revision when it is eligible for a motion proof. Any new revision needs its own motion proof and review. At `revision_requested`, retain the actual findings and address their cause within the remaining supported scope. Never resubmit an unchanged revision as a new approval.

## Spend a bounded repair budget

Read the run’s applicable attempt, time and render limits before starting. Keep annotations outside the sealed evidence directories. Additional files there invalidate verification. Preserve the last usable revision. Keep failed evidence and charge attempted work against its budget. Do not reset a counter by reinitializing the same brief. If the task uses a manual workflow without a limit, declare a finite trial budget suited to the authorized work.

1. Check artifact integrity and registration first. If the pose, crop, camera or source digest changed, restore a comparable pair before attributing a gain to modeling.
2. Identify the highest-impact failing dimension. A missing required part, unintended intersection or broken rig blocks readiness even when the main silhouette scores well. Keep per-view measurements, raw units and worst-frame witnesses separate from the appearance review.
3. Record a repair entry in the working notes. Include the revision and hash, observable defect, view or frame, hypothesis, control changed, expected direction of change, protected checks, observed result and remaining budget. Use the project’s actual schema for machine-readable reports.
4. Test one causal change against the locked baseline. Recheck adjacent views, linked motion and any earlier passes it could invalidate. Retain a revision as an improvement only if the target moves beyond measurement uncertainty and required checks do not regress. Preserve the previous winner on a tie.
5. After two ineffective attempts at the same fault, stop varying the same control. Run a distinguishing test. For example, mask out highlights and compare clay contours before spending another trial on the bevel. If the evidence rules out the current hypothesis, switch causes within budget.
6. On objective success, prepare the proof and review. On exhaustion, repeated identical results, missing required evidence or unsupported controls, retain the best defensible candidate and report the failing check, measured gap and next discriminating test. Continue independent checks that still add evidence. Do not relax a tolerance after seeing the result.

## Keep technical and human decisions separate

In the handoff, label each requested check **pass**, **fail**, **unverified** or **N/A with a reason**. Nocturne requires technical, likeness, art and motion checks. Its brief declares character and audio N/A for the silent product study. A rigid lid needs pivot and clearance checks. Skin weights can be N/A for this rigid object. An occluded seam or an unrendered angle is unverified. A promised blink that never occurs is a failed performance requirement. Preserve the CLI’s own status values verbatim in its files.

For the two sealed still sets run `python -m hamr.production compare "$job" r02 r03 "$job/blind" --blind` with a fresh output directory. Share only the two paired images with the reviewer and retain `producer-key.json` locally. The two sheets compare stills. For a preference trial, show the same registered angles, holdouts and synchronized motion at the same scale, duration and playback rate. Blind the labels and randomize order. Keep a private mapping to exact evidence hashes. Record the reviewer’s observation, affected view or frame, choice or tie and any disqualifying defect. Keep likeness, function, temporal quality and art direction separate. A technically valid take can lose every visual comparison. A preferred image can still fail a mechanical check.

Submit only the actual independent reviewer’s record for the matching revision. Never generate a human verdict or replace a required decision with N/A. After a change, verify the current hashes and request review of the changed evidence. Keep unattended runs pending where judgment is required.

## Bind a Nocturne review

1. At `awaiting_independent_review`, prepare the registered plates and overlays, matched beauty views and the selected `rNN-film/` folder for independent review. Keep the files local unless sharing is authorized. Inspect `closed.png`, `open.png`, `motion.mp4`, `motion.json` and `decoded.png`. Use the entire decoded movie to judge temporal behavior.
2. Use the **post-finish** `evidence` token from `status`. Keep the review file outside the sealed folders. The reviewer supplies `reviewer`, `evidence`, `frames`, `likeness`, `art` and `motion`. Use the actual reviewer’s identifier (2–96 characters, independent of the producer) and sorted, distinct, one-based frame numbers from 1–60 including 1, 30 and 60. Each judgment contains `result` (`accept` or `revise`) and a concrete `observation` of 12–3,000 characters that identifies a visible feature or defect.
3. Verify the receipt. A single `revise` requires a revision. `reviewed` records a decision on these bytes. It does not authenticate the reviewer or publish the result. Without a qualified independent reviewer, leave the judgments pending.

## Technique provenance

These are leads supplied in the user’s research report. The cards are original Hamr workflow instructions. They include no upstream code, scripts, assets or installed packages.

- [Blender Agent Studio evidence](https://github.com/ifBars/blender-agent-studio/blob/main/docs/plugin-quality-evidence.md) informed independent matched trials, six-view evidence and separation of technical checks from preference. The report’s lantern example passed technical checks and lost the visual vote 0–3. This is a reported example outside Hamr.
- [cc-blender-skill](https://github.com/RobLe3/cc-blender-skill) informed registration, contour overlays, multiview repairs and the limits of automatic face and fit judgments.
- [blender-skills](https://github.com/EL4CTEO/blender-skills) informed headless execution checks.
- [Blender Studio pipeline overview](https://studio.blender.org/tools/pipeline-overview/introduction) informed separation of work revisions, review and handoff.
