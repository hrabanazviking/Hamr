"""Common, absolute-frame environment description. SI units, Z up, linear sRGB."""

from __future__ import annotations

import math
import random
from typing import Annotated, Literal

from pydantic import Field, model_validator

from hamr.movie.project import Record, Text

Unit = Annotated[float, Field(ge=0, le=1)]
RGB = Annotated[list[Unit], Field(min_length=3, max_length=3)]
Position = Annotated[
    list[Annotated[float, Field(ge=-200, le=200)]], Field(min_length=3, max_length=3)
]
Extent = Annotated[list[Annotated[float, Field(ge=0.01, le=20)]], Field(min_length=3, max_length=3)]
Dimension = Annotated[int, Field(ge=64, le=3840, multiple_of=2)]


class View(Record):
    eye: Position
    aim: Position
    end_eye: Position
    end_aim: Position
    hfov: float = Field(gt=15, lt=110)


class Light(Record):
    sun: Position
    energy: float = Field(gt=0, le=20)
    color: RGB
    sky: RGB
    fog: RGB
    density: float = Field(ge=0, le=0.15)
    ev: float = Field(ge=-4, le=4)
    bloom: Unit
    display: Literal["Standard/sRGB"] = "Standard/sRGB"


class Boulder(Record):
    center: Position
    half_size: Extent
    yaw: float = Field(ge=-math.tau, le=math.tau)


class Plant(Record):
    base: Position
    height: float = Field(ge=0.01, le=20)


class Look(Record):
    rock: RGB
    wetness: Unit
    water: RGB
    roughness: Unit
    wind: Unit
    waves: Unit


class Scene(Record):
    schema_version: Literal["astrally.shore/1"] = "astrally.shore/1"
    name: Text
    reference: list[Text] = Field(min_length=3, max_length=12)
    seed: int = Field(ge=0, le=65535)
    fps: Literal[24, 25, 30, 48, 50, 60]
    frames: int = Field(ge=3, le=600)
    time_origin: float = Field(ge=0, le=3600)
    width: Dimension
    height: Dimension
    mock_width: Dimension
    mock_height: Dimension
    mock_start: int = Field(ge=0)
    mock_count: int = Field(ge=3, le=24)
    view: View
    light: Light
    look: Look
    ridges: list[
        Annotated[
            list[Annotated[float, Field(ge=-300, le=300)]], Field(min_length=44, max_length=44)
        ]
    ] = Field(min_length=4, max_length=4)
    rocks: list[Boulder] = Field(max_length=12)
    grasses: list[Plant] = Field(max_length=8)
    pines: list[Plant] = Field(max_length=40)

    @model_validator(mode="after")
    def limits(self) -> Scene:
        if (
            self.width * self.height > 2073600
            or self.mock_width > self.width
            or self.mock_width * self.height != self.width * self.mock_height
        ):
            raise ValueError("mock/full raster bounds or aspect mismatch")
        if self.mock_start + self.mock_count > self.frames:
            raise ValueError("mock interval outside timeline")
        if math.hypot(*self.light.sun) < 0.001 or self.light.sun[2] < 0:
            raise ValueError("expected direction toward daylight sun")
        for eye, aim in [(self.view.eye, self.view.aim), (self.view.end_eye, self.view.end_aim)]:
            if eye[2] < 0.05 or aim[1] <= eye[1] + 0.05:
                raise ValueError("camera must be above water and look along positive Y")
            previous = eye[1]
            for y, left, right, *heights in self.ridges:
                if y <= previous or left >= right or min(heights) < 0:
                    raise ValueError(
                        "ordered ridges, positive span and nonnegative elevation required"
                    )
                previous = y
        return self


def example() -> Scene:
    rng = random.Random(3291)
    ridges = []
    for index, y in enumerate([23.0, 38.0, 63.0, 97.0]):
        depth = y + 4
        heights = []
        for j in range(41):
            x = (j - 20) * 0.045
            valley = abs(x - [0.15, 0.29, 0.05, 0.17][index])
            h = max(
                0.0,
                valley * (0.27 + index * 0.052)
                - 0.065
                + index * 0.023
                + 0.026 * math.cos(16 * x + index * 4)
                + rng.uniform(-0.022, 0.023),
            )
            heights.append(round(depth * h, 4))
        ridges.append([y, -0.9 * depth, 0.9 * depth, *heights])
    rocks = [
        Boulder(center=[x, y, z], half_size=[a, b, c], yaw=t)
        for x, y, z, a, b, c, t in [
            (-1.52, -0.28, 0.06, 0.74, 0.62, 0.51, -0.4),
            (-2.05, 0.58, 0.08, 0.72, 0.51, 0.67, 0.74),
            (-0.85, -0.21, -0.03, 0.29, 0.24, 0.18, 0.37),
            (-1.38, -1.5, -0.06, 0.59, 0.36, 0.26, -0.2),
            (-0.61, -1.26, -0.04, 0.27, 0.23, 0.16, 0.8),
            (0.97, -1.85, -0.12, 0.45, 0.31, 0.23, -0.5),
            (2.13, 1.34, 0.01, 0.75, 0.42, 0.42, 0.25),
            (1.42, 1.22, -0.02, 0.29, 0.22, 0.18, -0.3),
            (2.85, 1.62, 0.01, 0.52, 0.53, 0.63, 0.2),
            (-3.6, 6.1, 0.02, 1.24, 0.76, 0.47, -0.3),
            (-2.3, 6.45, -0.07, 0.43, 0.4, 0.19, 0.3),
            (3.82, 5.75, -0.05, 0.82, 0.71, 0.32, 0.3),
        ]
    ]
    grasses = [
        Plant(base=[x, y, 0], height=h)
        for x, y, h in [
            (-1.91, 0.43, 0.89),
            (-1.17, 0.48, 0.66),
            (-1.48, 0.56, 1.12),
            (-0.88, -0.12, 0.33),
            (2.55, 1.22, 0.91),
            (2.3, 0.98, 0.62),
            (2.6, 0.96, 0.56),
            (-1.7, -1.53, 0.35),
        ]
    ]
    pines = []
    for i in range(40):
        sign = -1 if i < 22 else 1
        y = rng.uniform(12, 22)
        x = sign * rng.uniform(0.29, 0.66) * (y + 4)
        pines.append(
            Plant(base=[x, y, -0.03], height=rng.uniform(1.3, 6.9) * (abs(x) / (y + 4) + 0.54))
        )
    return Scene(
        name="First Light",
        reference=[
            "Low waterline. The pale copper sun sits just right of the valley centre. "
            "Keep its luminous reflection open.",
            "Read wet dark stone and groups of fine reeds in the near left, "
            "receding pine silhouettes and blue haze behind.",
            "A quiet, continuous rightward dolly. Small ripples move across the reflection "
            "without popping or broken silhouettes.",
        ],
        seed=815,
        fps=24,
        frames=72,
        time_origin=3.5,
        width=1280,
        height=720,
        mock_width=512,
        mock_height=288,
        mock_start=32,
        mock_count=8,
        view=View(
            eye=[0, -4, 1.06],
            aim=[0.2, 6, 0.78],
            end_eye=[0.42, -3.76, 1.02],
            end_aim=[0.28, 6, 0.78],
            hfov=61,
        ),
        light=Light(
            sun=[0.17, 1, 0.133],
            energy=5.2,
            color=[1, 0.61, 0.32],
            sky=[0.18, 0.34, 0.52],
            fog=[0.61, 0.65, 0.72],
            density=0.018,
            ev=-0.65,
            bloom=0.135,
        ),
        look=Look(
            rock=[0.175, 0.161, 0.14],
            wetness=0.87,
            water=[0.013, 0.079, 0.082],
            roughness=0.14,
            wind=0.55,
            waves=0.68,
        ),
        ridges=ridges,
        rocks=rocks,
        grasses=grasses,
        pines=pines,
    )


def packet(s: Scene, start: int, count: int, *, mock: bool) -> dict:
    """Metal float4 ABI. Both engines receive exactly the same input file."""
    if (
        type(start) is not int
        or type(count) is not int
        or type(mock) is not bool
        or start < 0
        or count < 1
        or start + count > s.frames
    ):
        raise ValueError("invalid frame slice")
    v, lighting, m = s.view, s.light, s.look
    width, height = (s.mock_width, s.mock_height) if mock else (s.width, s.height)
    data = [0.0] * 512
    data[8:40] = [
        *[a / math.hypot(*lighting.sun) for a in lighting.sun],
        lighting.energy,
        *lighting.color,
        lighting.ev,
        *m.water,
        m.roughness,
        *m.rock,
        m.wetness,
        *lighting.fog,
        lighting.density,
        m.wind,
        m.waves,
        s.seed,
        lighting.bloom,
        len(s.rocks),
        len(s.grasses),
        len(s.pines),
        4 if mock else 12,
        *lighting.sky,
        0.0,
    ]
    for j, r in enumerate(s.ridges):
        data[40 + 4 * j : 43 + 4 * j] = r[:3]
        data[56 + 41 * j : 97 + 41 * j] = r[3:]
    for j, b in enumerate(s.rocks):
        data[220 + 8 * j : 228 + 8 * j] = [*b.center, b.yaw, *b.half_size, s.seed + 19 * j]
    for offset, plants in [(316, s.grasses), (348, s.pines)]:
        for j, p in enumerate(plants):
            data[offset + j * 4 : offset + j * 4 + 4] = [*p.base, p.height]
    rows = []
    for frame in range(start, start + count):
        t = frame / (s.frames - 1)
        ease = t * t * (3 - 2 * t)
        data[:8] = [
            *[a + ease * (b - a) for a, b in zip(v.eye, v.end_eye, strict=True)],
            v.hfov,
            *[a + ease * (b - a) for a, b in zip(v.aim, v.end_aim, strict=True)],
            s.time_origin + frame / s.fps,
        ]
        rows.append(list(map(float, data)))
    return dict(
        width=width,
        height=height,
        fps=s.fps,
        start=start,
        count=count,
        sigma=max(0.5, width / 240),
        uniforms=rows,
    )
