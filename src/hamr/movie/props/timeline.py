"""Compile one object timeline into absolute poses and sample-owned effect events."""

from __future__ import annotations

import math
from collections.abc import Iterator
from typing import Annotated, Any, Literal

from pydantic import Field, model_validator

from ..project import Dimension, Name, Record, Text

Frame = Annotated[int, Field(ge=0)]
Coordinate = Annotated[float, Field(allow_inf_nan=False, ge=-1e5, le=1e5)]
Distance = Annotated[float, Field(gt=0, allow_inf_nan=False)]


class Key(Record):
    frame: Frame
    offset: list[Coordinate] = Field(min_length=3, max_length=3)


class Mark(Record):
    type: Literal["contact", "state"]
    name: Name


class Marker(Mark):
    frame: Frame


class Transition(Record):
    type: Literal["motion_start", "motion_stop"]


class Crossing(Record):
    type: Literal["distance"]
    meters: Distance
    every: Distance | None = None


class Cue(Record):
    id: Name
    when: Transition | Crossing | Mark = Field(discriminator="type")
    sound: Text
    gain_db: float = Field(default=0, ge=-60, le=0, allow_inf_nan=False)
    offset_samples: int = 0


class Entity(Record):
    id: Name
    kind: Literal["object", "collection"]
    name: Text
    start: Frame = 0
    keys: list[Key] = Field(
        default_factory=lambda: [Key(frame=0, offset=[0.0, 0.0, 0.0])], min_length=1
    )
    markers: list[Marker] = Field(default_factory=list)
    cues: list[Cue] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_track(self) -> Entity:
        """A target can also be stationary and carry only authored events."""
        frames = [key.frame for key in self.keys]
        if frames != sorted(set(frames)) or frames[0] or any(self.keys[0].offset):
            raise ValueError("Keys must increase strictly from frame 0 at the original position")
        if len({c.id for c in self.cues}) != len(self.cues):
            raise ValueError("Duplicate cue ID on entity")
        if len({(m.type, m.name, m.frame) for m in self.markers}) != len(self.markers):
            raise ValueError("Duplicate object marker")
        return self

    def pose(self, frame: int) -> list[float]:
        """Evaluate the absolute world-space translation in metres, without integration."""
        t = frame - self.start
        if t <= 0:
            return self.keys[0].offset
        for a, b in zip(self.keys, self.keys[1:], strict=False):
            if t <= b.frame:
                u = (t - a.frame) / (b.frame - a.frame)
                w = u * u * (3 - 2 * u)
                return [x + (y - x) * w for x, y in zip(a.offset, b.offset, strict=True)]
        return self.keys[-1].offset

    def times(self, condition: Transition | Crossing | Mark) -> Iterator[float]:
        """Yield local crossing frames. A segment owns the distance interval (lo, hi]."""
        if isinstance(condition, Mark):
            for marker in self.markers:
                if (marker.type, marker.name) == (condition.type, condition.name):
                    yield marker.frame
            return
        moving = False
        lo = 0.0
        index = 0
        for a, b in zip(self.keys, self.keys[1:], strict=False):
            length = math.dist(a.offset, b.offset)
            if isinstance(condition, Transition):
                active = length > 0
                if active != moving and active == (condition.type == "motion_start"):
                    yield a.frame
                moving = active
                continue
            if not length:
                continue
            # Invert the same monotone smoothstep used for rendering. The threshold
            # index never resets at a key or a seek, even on a direction reversal.
            hi = lo + length
            while True:
                target = condition.meters + index * (condition.every or 0.0)
                at_end = math.isclose(target, hi, rel_tol=1e-13)
                if target > hi and not at_end:
                    break
                fraction = min(1.0, max(0.0, (target - lo) / length))
                u = 1.0 if at_end else 0.5 - math.sin(math.asin(1 - 2 * fraction) / 3)
                time = a.frame + u * (b.frame - a.frame)
                yield round(time) if abs(time - round(time)) < 1e-9 else time
                if condition.every is None:
                    return
                index += 1
                if index > 10000 or condition.meters + index * condition.every <= target:
                    raise ValueError("Distance interval is too small")
            lo = hi
        if isinstance(condition, Transition) and moving and condition.type == "motion_stop":
            yield self.keys[-1].frame


class Scene(Record):
    version: int = Field(ge=1, le=1)
    blend: Text
    frames: int = Field(ge=1, le=3600)
    fps: int = Field(ge=1, le=60)
    rate: int = Field(ge=8000, le=96000)
    width: Dimension
    height: Dimension
    samples: int = Field(default=4, ge=1, le=128)
    entities: list[Entity] = Field(min_length=1)

    @model_validator(mode="after")
    def check_scene(self) -> Scene:
        """The complete cut must end on a sample boundary, as in Movie projects."""
        if self.frames * self.rate % self.fps or self.frames > 120 * self.fps:
            raise ValueError("Use a whole-sample duration up to 120 seconds")
        if len({obj.id for obj in self.entities}) != len(self.entities):
            raise ValueError("Duplicate entity ID")
        if len({(obj.kind, obj.name) for obj in self.entities}) != len(self.entities):
            raise ValueError("Duplicate Blender target")
        for obj in self.entities:
            if obj.start >= self.frames or obj.start + obj.keys[-1].frame > self.frames:
                raise ValueError(f"Track outside scene: {obj.id}")
            if any(obj.start + mark.frame >= self.frames for mark in obj.markers):
                raise ValueError(f"Marker outside scene: {obj.id}")
        return self

    def sample(self, frame: float) -> int:
        """Floor absolute frame boundaries exactly like Project.sample for integer frames."""
        if isinstance(frame, int):
            return frame * self.rate // self.fps
        exact = frame * self.rate / self.fps
        # Analytic inversion can place an exact sample a few ulps before its boundary.
        nearest = round(exact)
        return nearest if abs(exact - nearest) <= 1e-7 else math.floor(exact)

    def events(self) -> list[dict[str, Any]]:
        """Resolve cue bindings once, before slicing. Sound tails can span multiple slices."""
        results = []
        attempts = 0
        for obj in self.entities:
            for cue in obj.cues:
                for t in obj.times(cue.when):
                    attempts += 1
                    if attempts > 10000:
                        raise ValueError("Too many cues, increase the distance interval")
                    event_frame = obj.start + t
                    if event_frame == self.frames:
                        continue
                    sample = self.sample(event_frame) + cue.offset_samples
                    if not 0 <= sample < self.sample(self.frames):
                        raise ValueError(f"Offset moves {obj.id}/{cue.id} outside timeline")
                    owner = ((sample + 1) * self.fps - 1) // self.rate
                    results.append(
                        dict(
                            entity=obj.id,
                            cue=cue.id,
                            type=cue.when.type,
                            trigger_frame=event_frame,
                            frame=owner,
                            sample=sample,
                            sound=cue.sound,
                            gain_db=cue.gain_db,
                        )
                    )
        return sorted(results, key=lambda e: (e["sample"], e["entity"], e["cue"]))


def compile_scene(scene: Scene, start: int = 0, count: int | None = None) -> dict[str, Any]:
    """Return the half-open frame and PCM window and its exact absolute poses."""
    end = scene.frames if count is None else start + count
    if not 0 <= start < end <= scene.frames:
        raise ValueError("Invalid frame range")
    lo, hi = scene.sample(start), scene.sample(end)
    return {
        "version": 1,
        "fps": scene.fps,
        "rate": scene.rate,
        "width": scene.width,
        "height": scene.height,
        "samples": scene.samples,
        "start": start,
        "end": end,
        "sample_start": lo,
        "sample_end": hi,
        "targets": [{"id": e.id, "kind": e.kind, "name": e.name} for e in scene.entities],
        "events": [e for e in scene.events() if lo <= e["sample"] < hi],
        "poses": [
            {"frame": i, "offsets": {e.id: e.pose(i) for e in scene.entities}}
            for i in range(start, end)
        ],
    }
