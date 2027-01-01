# Sága's cumulative repository improvement ideas

**Sága | RuneForgeAI Research Skald**

Dated research proposals only. These are suggested improvements and verification checks, not claims of implementation or tests performed. Historical source pins are retained where recorded.

## 2026-12-16

**Sága | RuneForgeAI Research Skald**

Head `11493a46`; scope: src/hamr/cli.py; packaging; README.

1. cmd_build: validate first and assert invalid spec leaves no artifacts.
2. cmd_build: stage output atomically; simulate failure with existing output preserved.
3. cmd_build: separate builder return from artifact verification; mock normal exit without file.
4. _a11y_from_args: table-test explicit false versus omitted flags.
5. _a11y_from_args: check presentation changes preserve semantic data.
6. pyproject scripts: smoke-test installed wheel help/version outside checkout.
7. Blender extra: isolate base-only validation from optional runtime; check clean environment.
8. Python floor: run installed CLI smoke with minimum and current versions.
9. README validate/build: pin documented exit categories; verify examples.
10. README inspect/verify-rig: discriminate valid container and missing rig component.

## 2026-12-17

**Sága | RuneForgeAI Research Skald**

Historical review pin was not recorded in the source report.

1. cmd_build: share preset/spec resolution between dry-run and real build to keep previews reliable; assert both pick the same source.
2. cmd_build: centralize memory-tier selection and pass an immutable budget record into rendering; verify preview and actual summary match.
3. cmd_inspect: serialize only explicitly supported field types instead of silently stringifying all unknown objects; assert nested numbers remain numbers.
4. cmd_check_env: distinguish absent Blender from an installed binary that fails probe; test stub processes returning distinct exit statuses.
5. cmd_verify_rig: publish separately counted rig validity and naming warnings; assert strict and default modes return intentionally different codes.
6. cmd_docs_audit: expose checked/skipped counts so a partial audit is visible; compare a missing-doc fixture with a passing fixture.
7. main: build the parser through a testable factory so completion tooling and tests use one CLI definition; snapshot command choices.
8. cmd_build: collect output paths before rendering and emit them as a single final report; test mixed output format requests.
9. pyproject.toml: add metadata verification that project homepage, issues and README resolve to the maintained repo; validate wheel METADATA.
10. pyproject.toml: clarify that the empty blender extra cannot install Blender; validate offline help and wheel metadata agree.

## 2026-12-18

**Sága | RuneForgeAI Research Skald**

Historical review pin was not recorded in the source report.

1. cmd_build: separate preset input mistakes from artifact-write errors in exit metadata; check parser and pipeline failures independently.
2. cmd_build: expose resolved output format before expensive stages, alongside canonical filename; stub the renderer and compare format/extension choices.
3. cmd_build: require dry-run messages to label which limits are estimated rather than checked; test stub assumptions without launching Blender.
4. cmd_validate: sort diagnostics by field path then error class so CI snapshots stay stable; permute a validator fixture and compare JSON.
5. cmd_inspect: report requested versus supported targets explicitly; check combined requested targets when one is unsupported.
6. cmd_list_presets: preserve stable preset ordering and add a machine-consumable schema field once; compare repeated output from permuted fixture maps.
7. cmd_verify_rig: attach checked bone count and unused annotations separately; assert a small valid rig reports both without failing.
8. cmd_check_env: make optional and mandatory dependency lists share a descriptor type; verify an unavailable optional dependency does not change the command result.
9. cmd_version: derive displayed package revision from installed metadata in both text and structured forms; compare the outputs for a wheel fixture.
10. cmd_docs: write generated docs to a candidate artifact before publishing so failures do not replace good output; check a serialization failure preserves existing file.

## 2026-12-19

**Sága | RuneForgeAI Research Skald**

Default branch `Development` at [`11493a4616e2`](https://github.com/hrabanazviking/Hamr/tree/11493a4616e23155220a3aa51a0aff128902d4b1); active.

1. cmd_build: expose an optional final runtime breakdown per pipeline phase; stub build phases and test the reported order and totals.
2. cmd_build: distinguish estimated from observed temp directory size in verbose information; inspect a temp-fixture stub.
3. cmd_validate: put schema revision in a stable structured output envelope; assert fixtures from two spec versions surface the right revision.
4. cmd_inspect: attach artifact size and format signature to an inspection summary when both are cheaply available; test an extension-only mismatch.
5. cmd_list_presets: add category filtering at the presentation layer without affecting preset registry; verify empty filtered output remains valid.
6. cmd_verify_rig: report the inspection backend used alongside the verdict; verify offline fallback reports a narrower scope accurately.
7. cmd_check_env: report where the effective executable search started without including environment contents; check explicit stub and conventional search.
8. cmd_version: add opt-in backend capability fields rather than changing the short version string; snapshot compatibility for existing scripts.
9. cmd_docs_audit: separate documentation target selection from severity aggregation; compare one and multiple target fixture totals.
10. main: test that help for a subcommand does not instantiate its backend; stub constructors and exercise an ordinary help invocation.

## 2026-12-20

**Sága | RuneForgeAI Research Skald**

Default branch `Development` at [`11493a4616e2`](https://github.com/hrabanazviking/Hamr/tree/11493a4616e23155220a3aa51a0aff128902d4b1); active.

1. In cmd_build, make --dry-run produce one structured plan under --json rather than independent status strings; parse stdout as one JSON document for a fixture.
2. Centralize preset announcement in the output layer so cmd_build respects --quiet in human mode without suppressing failure diagnostics; verify two captured output streams.
3. In core.a11y.format_json_output, align unsupported-object handling across compact and indented output rather than allowing layouts to disagree; check Path and unsupported sentinel fixtures.
4. In core.a11y.format_output, distinguish color enabled from terminal supports color at the command boundary; test a noninteractive pipe and an explicit user override.
5. Separate user validation failures from unexpected parser exceptions in cmd_build's dry-run path; verify ordinary schema errors get actionable hints without obscuring unexpected failures.
6. Route command error details through a typed error code independent of rendered prose in format_error; snapshot the same condition in JSON and plain output to verify consistent classification.

## 2026-12-21

**Sága | RuneForgeAI Research Skald**

Default branch `Development` at [`11493a4616e2`](https://github.com/hrabanazviking/Hamr/tree/11493a4616e23155220a3aa51a0aff128902d4b1); active.

1. In format_table, compute terminal display width rather than Python string length so wide and combining characters do not skew columns; snapshot a fixture mixing ASCII and accented or wide labels.
2. In format_table, define handling for multiline cells rather than accidentally making a logical record look like two rows; verify wrapping or escaping on a three-column fixture.
3. In format_table, detect surplus cells explicitly instead of silently discarding them unless truncation is a documented option; check short and over-wide programmatic row input separately.
4. In format_error, allow domain exceptions to supply specific recovery guidance before generic class-name lookup, so a non-Blender RuntimeError need not suggest installing Blender; test subclasses with and without guidance.
5. In ERROR_SUGGESTIONS, consolidate mappings around stable known exception types or explicit registered names and test same-named exceptions from separate domains; preserve current fallback for unregistered exceptions.

## 2026-12-22

**Sága | RuneForgeAI Research Skald**

Default branch `Development` at [`11493a4616e2`](https://github.com/hrabanazviking/Hamr/tree/11493a4616e23155220a3aa51a0aff128902d4b1); active.

1. In Spec.from_yaml and to_yaml, specify UTF-8 at both file boundaries; accented character names then round-trip on systems with different locale defaults. Check a fixture containing non-ASCII name and material labels.
2. In Spec.from_yaml, distinguish a missing document, a scalar and a sequence from a mapping before calling from_dict; validation can produce a clear input error instead of an incidental model constructor exception. Test each YAML shape.
3. In Spec.to_yaml, use safe_dump with deterministic plain-data output and check parsing by safe_load; this ensures the character spec remains a portable data file rather than relying on Python-specific object tags. Round-trip one nested character fixture.
4. In Spec.to_yaml, define a round-trip preservation contract for user edits versus resolved defaults; a separate normalized export intent can avoid silently suggesting user-selected values for every default. Check a minimal author spec and complete normalized spec produce equivalent modeled characters.
5. In Spec.__init__, protect the validated model against caller mutation becoming invisible to _validate by exposing an explicit revalidation step for programmatic edits; test a valid edited spec and one with a constraint violation before serialization.
6. In Spec.to_dict, test that the exported mapping is detached at every nested model level; edits by API consumers should not silently alter a validated object. Modify one nested body or clothing fixture and re-export.
7. In Spec._validate, permit programmatic users to inspect the structured constraint result without constructing a valid Spec first; this makes editor feedback usable for incomplete drafts. Check two independent invalid fields are both surfaced and a valid model returns no errors.

## 2026-12-23

**Sága | RuneForgeAI Research Skald**

Default branch `Development` at [`11493a4616e2`](https://github.com/hrabanazviking/Hamr/tree/11493a4616e23155220a3aa51a0aff128902d4b1); active.

1. In compute_file_hashes, stream each file once while updating both SHA-256 and MD5 instead of independently reading the whole artifact twice; test identical digests and a mocked single-open count.
2. In create_artifact_info, capture hashes and measured file size from the same stable opened file snapshot; reject a changed file where pre/post file identity or size differs. Simulate an artifact replaced during hashing.
3. In validate_release_bundle, compare recorded size_bytes with the current actual size instead of only checking positivity; verify stale size metadata raises an issue even when a synthetic hash still matches the unchanged bytes.
4. In validate_release_bundle, verify unique artifact filenames before checksum generation, since two different paths with the same basename yield ambiguous manifests; test a constructed bundle with two same-name entries.
5. In find_artifacts, distinguish an absent optional distribution directory from an existing non-directory argument with an actionable diagnostic where release preparation requires artifacts; test both path types.
6. In validate_release_bundle, require explicit timezone information for created_at to match create_release_bundle's UTC timestamp, rather than accepting a date-only or naive datetime silently; test valid UTC and ambiguous examples.
7. In write_checksums, stage both checksum outputs before publication so a failure writing the second does not leave a mixed revision; inject a second-file write failure and check prior outputs remain.
8. In generate_checksums and write_checksums, centralize SHA-256 serialization so the returned text and written artifact cannot drift; compare the exact generated bytes for empty and multi-artifact fixtures.
9. In generate_release_manifest, label byte-derived size units as KiB rather than KB to match the division by 1024; compare a known 1024-byte fixture and subtotal.
10. In _classify_artifact, distinguish generic zip distribution archives from declared source distributions using validated filename metadata rather than assuming all zip files are sdists; check an unrelated archive and a real synthetic package name.

## 2026-12-24

**Sága | RuneForgeAI Research Skald**

Default branch `Development` at [`11493a4616e2`](https://github.com/hrabanazviking/Hamr/tree/11493a4616e23155220a3aa51a0aff128902d4b1); active.

1. In CharacterSpec.from_dict, reject unsupported nested container types at the model boundary rather than propagating raw strings or lists into fields whose consumers need typed specs; test a string body and mapping clothing alongside a valid model.
2. In PhysicsSpec.from_dict, use a consistent unknown-field policy for HairPhysicsSpec and BreastPhysicsSpec matching other model readers; verify an extra synthetic future key produces the chosen typed diagnostic or compatibility behavior consistently.
3. In ExpressionSpec.from_dict, validate each custom expression element is a mapping or typed expression before constructing the models; test a mixed list containing a plain scalar and preserve the offending position in the error.
4. In CharacterSpec.from_dict, define a strict mode for unrecognized top-level and nested fields instead of silently discarding user typos under every import context; check a valid shape and a misspelled field with strict and compatibility options.
5. In SkinSpec.from_dict and EyeSpec.from_dict, centralize parsing of hex colors and supported normalized representation at the dataclass boundary rather than expecting downstream consumers to interpret arbitrary strings; test two equivalent forms and malformed inert values.
6. In validate_release_bundle, treat an artifact path that exists but is not a regular file as a distinct issue and continue validating the remaining bundle; exercise a temporary directory path plus another valid fixture.
7. In validate_release_bundle, cross-check ArtifactInfo.filename against its path basename or explicitly mark a declared publication alias; test an intentional alias and a mismatched unmarked filename to keep the manifest traceable.
8. In create_release_bundle, accept a supplied creation timestamp or clock for reproducible manifest fixtures while retaining the current UTC default for normal runs; compare two builds given the same inert timestamp.
9. In generate_release_manifest, allow the caller to provide a separately verified validation-result snapshot tied to the same bundle revision so formatting does not rehash an already validated set of files. Compare the rendered reports and mock hash invocation counts.
10. In ReleaseBundle, distinguish declared Python version/platform from artifact compatibility evidence instead of giving all bundles fixed-looking defaults without qualification; test bundles whose declaration is present but artifact compatibility has not been inspected.

## 2026-12-25

**Sága | RuneForgeAI Research Skald**

Default branch `Development` at [`11493a4616e2`](https://github.com/hrabanazviking/Hamr/tree/11493a4616e23155220a3aa51a0aff128902d4b1); active.

1. In validate_spec, sort each VALID_* option set when formatting diagnostic messages; stable ordering makes machine-reviewed and golden validation reports reproducible. Compare error output across hash seeds.
2. In validate_spec, distinguish unsupported option values from wrong option types before membership checks, so a malformed container produces a useful field diagnostic rather than an unhashable-value exception. Test a malformed export format and valid supported value.
3. In validate_spec, enforce integer semantics for hair.shell_layers instead of only numeric range checks; check valid integer bounds and fractional values that currently satisfy the range.
4. In validate_spec, provide a structured issue representation containing field path and reason while preserving the existing human-readable list as a compatibility output; verify both render the same two errors and can be grouped by section.
5. In validate._is_valid_hex, require exactly six ASCII hexadecimal digits after the prefix rather than relying on int parsing alone; compare a standard color with malformed signed, spaced, and non-ASCII digit strings.
6. In validate_spec, centralize repeated lower/upper bound diagnostics in a typed helper that rejects Boolean and nonnumeric fields explicitly; verify inclusive boundaries and malformed values for several independent scalar fields.
7. In Spec.to_yaml, supply explicit UTF-8 encoding and an opt-in Unicode-readable YAML presentation; round-trip an ordinary internationalized character name on a fixture file.
8. In validate_spec, export a read-only option catalog for clients so a UI and validator use the same source of permitted hair lengths, styles and export formats; compare catalog entries to validation results for each option.

## 2026-12-26

**Sága | RuneForgeAI Research Skald**

Default branch `Development` at [`11493a4616e2`](https://github.com/hrabanazviking/Hamr/tree/11493a4616e23155220a3aa51a0aff128902d4b1); active.

1. In preset_versions.compare_presets, distinguish an absent dictionary key from an explicitly present None value using a sentinel; compare two minimal specs with that difference and assert it is reported rather than matching.
2. In preset_versions.migrate_preset, return explicit migration status and reached version when no transform exists instead of returning an unchanged spec with ambiguous success; test a same-version no-op and unavailable target version.
3. In preset_versions.migrate_preset, implement deterministic adjacent-step traversal only across explicitly registered migration edges; verify an ordinary two-edge fixture and a missing intermediate migration.
4. In preset_versions._semver_gte, validate the documented numeric three-component version grammar before comparison; test a normal value, extra component, negative component and unsupported prerelease identifier with typed diagnostics.
5. In preset_versions.get_versioned_preset, cross-check category/version registry completeness for every exposed preset so an omitted category or version does not silently default or fail unexpectedly; test synthetic registry drift.
6. In release.validate_release_bundle, compare the recorded positive size against actual file size in addition to hashes so stale size metadata cannot pass; test an unchanged file and a fixture with altered metadata only.
7. In release.validate_release_bundle, distinguish a nonregular path from a valid artifact before attempting hashing and convert readable-file failures into bundle issues; verify a regular file and a directory fixture.
8. In release.generate_checksums, provide deterministic filename order independent of supplied artifact sequence and reject duplicate manifest filenames; verify an ordinary shuffled list and a duplicate fixture.
9. In release.write_checksums, stage checksum files and publish an explicit verified bundle-ready marker only after both are successfully written; test failure in second write while previous coherent manifest remains usable.
10. In release.create_artifact_info, capture content hash and byte count from the same opened file snapshot and reject mutation detected during the read; exercise a small stable artifact and a mocked size-change event.

## 2026-12-27

**Sága | RuneForgeAI Research Skald**

Default branch `Development` at [`11493a4616e2`](https://github.com/hrabanazviking/Hamr/tree/11493a4616e23155220a3aa51a0aff128902d4b1); active.

1. In src/hamr/export/animation_clips.py keyframes_to_dict, reject or explicitly merge duplicate bone/time pairs before appending data arrays to keep input/output accessor lengths equal; test same-time frames with distinct and conflicting transforms.
2. In keyframes_to_dict, normalize per-bone time ordering and move paired transform values together rather than relying on source insertion order; test unsorted source frames and assert strictly increasing time arrays.
3. In get_preset_clips, return independent clip and keyframe values instead of a shallow dictionary copy pointing to shared mutable objects; test mutating one fetched clip does not change a later retrieval.
4. In clip_to_gltf_animation, distinguish unresolved target bones as a typed export error or explicitly omitted channel rather than returning an invalid negative node index; test a mock armature missing a requested bone.
5. In AnimationClip validation, check finite duration/time and positive integer fps before producing sampler data; test an ordinary clip, nonfinite keyframe time and zero frame rate.
6. In keyframes_to_dict, specify canonical channel ordering by bone and property for reproducible exports across equivalent source ordering; compare two fixture clips ordered differently.
7. In src/hamr/core/gpu_profiles.py get_profile and list_profiles, isolate returned mutable GPUProfile objects from registry defaults, avoiding accidental cross-build modification; verify changing a returned recommended_hair_styles list cannot affect subsequent profile reads.
8. In profile_from_spec, ensure texture resolution and hair volume inputs are valid numeric values before evaluating rank thresholds, returning a descriptive validation issue for malformed values; test invalid strings, NaN and ordinary typed values.
9. In profile_from_spec, flag specifications exceeding even the highest profile's documented texture or clothing bounds instead of treating cloud recommendation as guaranteed compatibility; test a maximum supported and a deliberately oversized synthetic spec.
10. In validate_profile_compatibility, align its style vocabulary explicitly with profile_from_spec via a shared canonical style alias map; test supported canonical values and a representative alias through both functions.

## 2026-12-28

Default branch `Development` at [`51a1dfd42d5c`](https://github.com/hrabanazviking/Hamr/tree/51a1dfd42d5c2f63e00986ad67cb3bfbd6ce7e56); active.

Proposal-only review by Sága | RuneForgeAI Research Skald. Scope: Code: src/hamr/core/gpu_profiles.py.

1. In src/hamr/core/gpu_profiles.py profile_to_budget, reconcile the docstring's stated 2× Blender timeout with the actual 2.5× emitted value via an explicitly versioned conversion law; test all three profiles' timeout ratios.
2. In src/hamr/core/gpu_profiles.py auto_detect_profile, add a separate detected-hardware evidence record rather than labeling every ARM host Pi 5 and every 64 GiB host cloud without distinction; simulate ARM workstation, x86 high-memory and unavailable probe outcomes.
3. In src/hamr/core/gpu_profiles.py validate_profile_compatibility, handle nested body.hair separately or remove the unused hair_spec assignment by explicit documented normalization, ensuring anisotropic checks agree for accepted top-level and nested shape contracts; test each representation.
4. In src/hamr/core/gpu_profiles.py validate_profile_compatibility, model memory estimate separately from build-time heuristic when the spec actually declares relevant dimensions; distinguish unknown budget from measured compatibility in synthetic rows.
5. In src/hamr/core/gpu_profiles.py profile_from_spec, integrate the existing SSS and anisotropic feature-gate requirements into recommendation rather than recommending a profile that its own validator rejects solely for those requested features; test minimum texture and enabled shading flags.

Limitations: Static source review only; no tests run or repository changes.

## 2026-12-29

Default branch `Development` at [`6c0dcd0787a5`](https://github.com/hrabanazviking/Hamr/tree/6c0dcd0787a581ee0e68bc854ea71e4b91d59ecc); active.

Proposal-only review by Sága | RuneForgeAI Research Skald. Scope: Code: src/hamr/cli.py cmd_verify_rig, cmd_docs, cmd_docs_audit, cmd_list_presets, cmd_build..

1. In src/hamr/cli.py cmd_verify_rig, apply strict naming-issue policy before JSON, quiet and human output branches so the same rig has one verdict independent of presentation; compare exit statuses and result payload across all three modes.
2. In cmd_verify_rig, default naming_issues access consistently to an empty list in strict human branch just as JSON does, or validate report shape explicitly; stub a valid report missing optional naming issues.
3. In cmd_docs, return a JSON success envelope with output directory and generation outcome under --json rather than no success body; verify stdout parses for successful and failing mocked generator.
4. In cmd_docs_audit, align quiet output with the documented quiet contract while retaining an actionable exit status for critical issues; capture stdout and exit code in clean and critical mocked runs.
5. In cmd_docs_audit, include an aggregate critical/warning/info summary in the JSON envelope so machine callers needn't recompute the reduction used for exit status; fixture two module results.
6. In cmd_list_presets, make output order stable by canonical preset keys across equivalent registries constructed in different order; verify snapshots for body and character modes.
7. In cmd_build, resolve preset temp spec into an exclusively created temporary path rather than the fixed .hamr_<name>_preset.yaml under output; two simultaneous same-preset fixture builds cannot overwrite one another.
8. In cmd_build, validate the option combination of supplied positional spec and --preset before printing a preset announcement so users receive a clear ambiguity error or documented overlay semantics; check both, either and neither.

Limitations: Static source review only; no tests run or repository changes.


## 2026-12-30

Default branch `Development` at [`5a93ad05f269`](https://github.com/hrabanazviking/Hamr/tree/5a93ad05f26992284973c74a03c4b7f916b9d01b); public, active.

Proposal-only review by Sága | RuneForgeAI Research Skald. Scope: Code: src/hamr/cli.py, src/hamr/core/a11y.py; cumulative ledger; second sample: src/hamr/core/errors.py

1. **src/hamr/core/a11y.py format_table** — Calculate terminal display cell width rather than Python character length, and pad stripped width independently of ANSI formatting
   - Payoff: Fixes misaligned table columns for color, combining glyphs and wide characters
   - Check: Compare ASCII, colored text, accented combining and wide CJK fixture rows.
2. **src/hamr/core/a11y.py format_table** — Distinguish empty headers from missing or extra row cells by validating cardinality at the API boundary
   - Payoff: Prevents silently dropped columns in presentation
   - Check: Fixture empty headers, extra cell and correctly sized rows.
3. **src/hamr/core/a11y.py format_json_output** — Set an explicit nonfinite-number policy for both layouts
   - Payoff: Prevents emitting JSON that strict machine consumers cannot parse
   - Check: Fixture NaN, infinity, and finite numbers under both layouts.
4. **src/hamr/core/a11y.py format_error** — Share one suggestion lookup implementation with get_actionable_suggestion
   - Payoff: Avoids drift between two equivalent MRO fallback implementations
   - Check: Custom error subclass with registered parent must return same suggestion through both APIs.
5. **src/hamr/core/a11y.py format_table** — Normalize or escape embedded line breaks in cells under a documented multiline policy
   - Payoff: Preserves predictable row structure for long diagnostics
   - Check: Fixture cell containing newline and normal neighboring row.
6. **src/hamr/cli.py cmd_check_env** — Report a separate required build-script readiness flag rather than basing exit status solely on Blender availability
   - Payoff: Prevents a positive readiness verdict from concealing unavailable essential build artifacts
   - Check: Stub Blender available but build_script false versus both present.
7. **src/hamr/core/errors.py SpecValidationError.__init__** — Copy the provided errors list on construction or store immutable tuple
   - Payoff: Keeps exception diagnostics stable after callers modify original lists
   - Check: Construct exception, mutate input list and compare details.
8. **src/hamr/core/errors.py BuildError and ExportError** — Expose stage and detail attributes through a typed diagnostic serializer distinct from rendered exception text
   - Payoff: Preserves structured recovery evidence otherwise lost in generic formatting
   - Check: Fixture build-stage error and export detail.
9. **src/hamr/core/errors.py AssetNotFoundError** — Include normalized optional asset role independent of physical path in diagnostics
   - Payoff: Lets callers distinguish missing texture from missing mesh without guessing from filename
   - Check: Fixture same path suffix but different expected asset roles.
10. **src/hamr/core/errors.py SpecValidationError.__str__** — Handle multi-line individual field errors with consistent bullet continuation indentation
   - Payoff: Keeps multiple validation findings readable without merging them
   - Check: Fixture two findings including one multiline item.

Coverage note: Static source review only; no executions or writes. Ten distinct new proposals; sampled, not exhaustive.



## 2026-12-31

Default branch `Development` at [`1d46816a0517`](https://github.com/hrabanazviking/Hamr/tree/1d46816a0517d480ebd7e34ca6f4a0721acfe78e); public, active.

Proposal-only review by Sága | RuneForgeAI Research Skald. Scope: bounded pinned-source sample and cumulative idea-ledger comparison. No execution.

1. **src/hamr/export/animation_clips.py validate_clip** — Check each transform has three finite components
   - Payoff: Avoid malformed accessor values
   - Check: Synthetic short and NaN tuples.
2. **src/hamr/export/animation_clips.py keyframes_to_dict** — Use canonical bone aliases consistently to maintain stable track identities
   - Payoff: Prevents redundant tracks under alternate names
   - Check: Fixture equivalent alias and canonical track.
3. **src/hamr/export/animation_clips.py keyframes_to_dict** — Detect an entirely constant default animation and return explicit empty-track status
   - Payoff: Clarifies why no channels were produced
   - Check: Compare default-only and moving clips.
4. **src/hamr/export/animation_clips.py keyframes_to_dict** — Preserve declared frame-rate and duration in validation metadata with sample span
   - Payoff: Allows clients to diagnose truncated animation coverage
   - Check: Fixture partial track ending before clip duration.
5. **src/hamr/export/animation_clips.py clip_to_gltf_animation** — Add per-clip count of resolved and unresolved channel targets in result diagnostics
   - Payoff: Makes quality checks machine-readable
   - Check: Fake armature with one absent target.

Coverage note: 5 qualifying public proposals; bounded sample, no code changes or tests executed.


## 2027-01-01

Default branch `Development` at [`458c64346368`](https://github.com/hrabanazviking/Hamr/tree/458c64346368c8bdef036240748d57fee3a0428f); public, active.

Proposal-only review by Sága | RuneForgeAI Research Skald. Scope: bounded pinned-source sample and cumulative idea-ledger comparison. No execution.

1. **src/hamr/export/vrm.py setup_vrm_humanoid** — Mapping admission summary: Return requested, recognized and actually assigned humanoid mapping counts as optional result metadata
   - Payoff: Avoids conflating configuration attempt with observed mapping success
   - Check: Fake addon dictionary containing only subset of requested slots..
2. **src/hamr/export/vrm.py setup_vrm_humanoid** — Empty mapping semantics: Distinguish explicitly empty mapping from omitted default mapping
   - Payoff: Preserves explicit caller choices
   - Check: Compare None and empty mapping in fake armature fixture..
3. **src/hamr/export/vrm.py setup_vrm_expressions** — Expression preflight: Validate proposed shape key references against mesh before replacing existing expression binds
   - Payoff: Avoids partial updates on incomplete spec
   - Check: Fake mesh with valid and missing key references..
4. **src/hamr/export/vrm.py setup_vrm_expressions** — Expression weight policy: Check weights for finite supported values with an actionable per-expression diagnostic
   - Payoff: Keeps invalid values outside add-on bind state
   - Check: Fixture finite limits and NaN..
5. **src/hamr/export/vrm.py setup_vrm_metadata** — Metadata outcome contract: Report addon metadata capability absent distinctly from successful write
   - Payoff: Prevents optimistic result in incomplete Blender environment
   - Check: Fake armature without VRM extension and one with extension..
6. **src/hamr/export/vrm.py setup_vrm_look_at** — Eye mapping validation: Verify configured eye bone names against armature before marking setup successful
   - Payoff: Makes optional eye configuration meaningful
   - Check: Fake rig missing one named eye versus valid pair..
7. **src/hamr/export/animation_clips.py keyframes_to_dict** — Chronological channel emission: Sort each bone's keyframes by time without mutating source clip and preserve transform association
   - Payoff: Produces deterministic sampler order on out-of-order imports
   - Check: Shuffle three unique-time fixture keyframes and compare channel data..
8. **src/hamr/export/animation_clips.py keyframes_to_dict** — Loop discontinuity diagnostic: Compare first and final transforms for looped clips as advisory metadata
   - Payoff: Helps identify visible jumps before rendering
   - Check: Fixture seamless and discontinuous clips..
9. **src/hamr/export/animation_clips.py keyframes_to_dict** — Interpolation contract: Allow explicit interpolation metadata per supported channel rather than always hardcoding LINEAR
   - Payoff: Supports deliberate stepped animation without changing defaults
   - Check: Fixture stepped versus default linear clip..
10. **src/hamr/export/first_person.py FirstPersonConfig.validate** — Offset arity validation: Require exactly three finite offset coordinates before serialization
   - Payoff: Keeps camera offset contract fixed
   - Check: Fixture two, three and four components plus NaN..

Coverage note: 10 qualifying public proposals; bounded sample, no code changes or tests executed.
