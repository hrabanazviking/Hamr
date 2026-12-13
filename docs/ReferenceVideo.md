# Review a local reference video

Use a clip you have permission to analyze. Run from the Hamr checkout with the project
Python environment, Pillow, FFmpeg and ffprobe available. The analyzer reads a local MOV,
MP4, M4V, MKV or WebM file. It pins the demuxer and file protocol. It never downloads
a link, uploads footage, modifies a project, or identifies an original prompt or model.

```sh
.venv/bin/python -m hamr.reference_video harbor.mov output/harbor-review
```

Choose a fresh output directory for each pass. Open `storyboard.png` and `review.md`
together. The brief links to each PNG under `stills/`. Additional sheets start at
`storyboard-02.png` after eight shots. Keep these files private with the original.
A successful command prints the absolute path to `analysis.json`, the mode and shot count.
If decoding or extraction fails, no review package is published.

## Correct the cut list

The default compares consecutive 160 × 90 RGB frames with FFmpeg's scene filter.
A reported score of at least 0.30 marks the first frame of a proposed new shot.
A flash or rapid pan can trigger a false cut. A dissolve or similar colors can hide one.
Play through the boundaries before accepting them. These commands are alternatives.

```sh
.venv/bin/python -m hamr.reference_video harbor.mov output/harbor-sensitive --threshold 0.18
.venv/bin/python -m hamr.reference_video harbor.mov output/harbor-locked --cut 1.5 --cut 95/24
.venv/bin/python -m hamr.reference_video harbor.mov output/harbor-take --single-shot
```

Thresholds span (0, 1]. Manual cuts replace all estimates. Enter increasing times in
seconds from the first displayed frame. Each cut snaps to the first frame at or after
that instant. Zero, duplicate snapped frames, and cuts past the last frame start fail.
Use fractions for exact edit points. The single-shot option skips detection entirely.

## Read the evidence

`analysis.json` uses schema `hamr.reference_video.v1`. Paths are relative to its folder.
Times on the sheet are rounded to milliseconds. Use the integer ticks for editing.

| Field | Meaning |
| --- | --- |
| `source.name`, `source.sha256` | Filename and hash of the source bytes, checked before and after extraction. |
| `measured.format`, `measured.video`, `measured.audio_streams` | Selected ffprobe fields for the container, first video stream excluding cover art, and all audio streams. Rate and time-base fractions keep their original strings. Missing fields remain absent. |
| `measured.origin_pts`, `decoded_frames`, `duration_s`, `end_source` | First presentation tick, actual decoded count, video span and basis for the exclusive end. The last decoded duration takes priority, then the video stream end. Unknown end or non-increasing timestamps fail. |
| `measured.audio` | Null without audio. Otherwise the first audio stream's index, input integrated loudness in LUFS, true peak in dBTP and silence intervals from the first audio frame. A silent or too-short signal can yield null levels. Silence means below −40 dB for at least 0.25 seconds. Check stream offsets before aligning to video. |
| `segmentation` | Mode `estimated` includes threshold and candidate frame scores. Mode `manual` records requested seconds as rational strings. Mode `single` forces one span. The scores are measurements. The interpretation as cuts is an estimate. |
| `shots[]` | Report-local `id` such as `s001`. Each pair `start_frame/end_frame`, `start_pts/end_pts`, `start_s/end_s` gives the same half-open interval in zero-based displayed frames, absolute video ticks and relative seconds. |
| `shots[].samples` | `first`, `mid` and `last` each carry `frame`, `pts`, `time_s` and `path`. Midpoint is the frame on screen halfway through the time interval. A short shot may share frames. PNG previews fit within 960 × 960 pixels. |
| `storyboards` | Ordered list of contact sheet filenames. |

For variable-rate input, use `(pts - origin_pts) * Fraction(video["time_base"])` in
Python. Multiply by the intended project fps and round each absolute boundary once.
Check for collapsed shots and the movie project's minimum duration and audio alignment.
A source frame index alone cannot carry variable-rate timing into a fixed-rate project.

## Independent review and movie handoff

Copy [the example review](../examples/reference-video-review.json) per issue and reviewer.
Its harbor scene is hypothetical. Use the same accepted reference hash and candidate
hash for every reviewer. Keep their first passes independent.

1. Watch the shot with handles on both sides. Record the source shot, target time,
   category and concrete difference from the accepted take. Check framing, identity,
   motion, lighting, continuity or sound. Distinguish what happened from a proposed cause.
2. Grade realism only when requested. For stylized animation, compare the intended
   silhouette, posing, eye line and timing. Keep intentional exaggeration.
3. Propose one change with a visible or audible pass criterion. Retest that shot with
   other controls fixed. Stop at acceptance or two retries. Respect a smaller project
   budget and record unresolved issues when it runs out.
4. Keep reviewer observations separate from new creative direction. With the movie
   workflow available, produce one evidence record per accepted observation.

```sh
.venv/bin/python -m hamr.movie evidence output/harbor-review/analysis.json harbor.mov s002 \
  --by reviewer-a --note "The lantern clears the roof before the chime."
```

The movie command verifies the source hash and emits a JSON object for
`shots[].recipe.evidence[]`. It preserves the source shot ID, `time_base`, `start_pts`
and `end_pts`. Add only reviewed observations. Translate approved keywords into
`direction` and recipe fields such as `composition`, `camera_start`, `camera_end`,
`lighting`, `palette` and `sound`. A recipe's `sound_frame` is relative to the target shot.
Keep the issue log outside the strict movie schema. Review acceptance stays with the producer.

## Sources and optional briefs

The local probe, edit review and three stills per shot take inspiration from
[GPT-code-video-skills](https://github.com/zhenbai123/GPT-code-video-skills) and
[its reference probe](https://github.com/zhenbai123/GPT-code-video-skills/blob/main/scripts/reverse_video_probe.py).
Its [NOTICE](https://github.com/zhenbai123/GPT-code-video-skills/blob/main/NOTICE)
credits [rea-video](https://github.com/JuneYaooo/rea-video) under Apache-2.0 and
identifies separate catalog sources. Hamr implements this workflow independently.
No upstream code or skill catalog is installed or run.

These creator reports supply optional ideas. They do not establish how a file was made.

- [MiraMusic_AI](https://x.com/MiraMusic_AI/status/2131577164231512152)
  ([mirror](https://teapawt.org/MiraMusic_AI/status/2131577164231512152)) describes
  editing existing dance footage against a YouTube style reference. For a local brief,
  keep the supplied performance and compare cut cadence. Character generation is outside
  that reported task.
- [alin_zone](https://x.com/alin_zone/status/2131613273611247986)
  ([mirrored profile](https://www.xitter.cf/alin_zone)) shares a refinement prompt
  credited to 卡兹克. Independent reviewers explain cues that undermine a filmed look.
  When that look is requested, compare against an approved local capture before retesting.
  The post does not establish that actual capture files were supplied.
- [xikhar](https://x.com/xikhar/status/2131710174582960467)
  ([mirror](https://nitter.gq/xikhar/status/2131710174582960467)) names Astra, Unreal,
  fal and Blender. The prompt and each tool's role remain undisclosed.

## Reproduce the checks

```sh
.venv/bin/python -m pytest -q tests/test_reference_video.py tests/test_reference_video_cli.py
```

The generated two-second fixture changes from yellow to blue at exactly frame 10 of
20 at 10 fps. Its tone ends at one second with a 1 ms tolerance on the silence boundary.
A continuous pan has no cut or audio stream. Further cases cover a delayed variable-rate
track, fully silent PCM, embedded mix notes, malformed input and failed output staging.
