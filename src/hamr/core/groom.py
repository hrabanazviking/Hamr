"""Portrait hair curves. Distances are metres, counts refer to the final render."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class GroomSpec:
    preset: str = "cinematic"
    guide_count: int = 1500
    strand_count: int = 120000
    points: int = 32
    root_radius: float = 0.00004
    tip_radius: float = 0.000004
    clump_factor: float = 0.35
    flyaway_ratio: float = 0.02
    viewport_ratio: float = 0.1
    seed: int = 42
    upper_count_per_eye: int = 140
    lower_count_per_eye: int = 60
    max_upper_length: float = 0.012
    max_lower_length: float = 0.007
    melanin: float = 0.03
    roughness: float = 0.3
    ior: float = 1.55
    samples: int = 512
    device: str = "metal"
    dynamics: bool = False

    @classmethod
    def from_dict(cls, data: dict) -> GroomSpec:
        if not isinstance(data, dict):
            raise ValueError("hair.groom must be a mapping")
        unknown = data.keys() - cls.__dataclass_fields__.keys()
        if unknown:
            raise ValueError(f"Unknown hair.groom options: {sorted(unknown)}")
        defaults = {}
        if data.get("preset") == "anime":
            defaults = dict(guide_count=750, strand_count=24000, points=24, samples=256)
        return cls(**(defaults | data))

    def errors(self) -> list[str]:
        errors = []
        if self.preset not in ("cinematic", "anime", "realtime"):
            errors.append("hair.groom.preset must be cinematic, anime or realtime")
        if self.device not in ("metal", "cpu", "auto"):
            errors.append("hair.groom.device must be metal, cpu or auto")
        if not isinstance(self.dynamics, bool):
            errors.append("hair.groom.dynamics must be boolean")
        for name, low, high in (
            ("guide_count", 64, 3000),
            ("strand_count", 100, 150000),
            ("points", 16, 64),
            ("seed", 0, 2147483647),
            ("upper_count_per_eye", 1, 500),
            ("lower_count_per_eye", 1, 500),
            ("samples", 1, 4096),
            ("root_radius", 1e-6, 0.0002),
            ("tip_radius", 1e-7, 0.0002),
            ("max_upper_length", 0.001, 0.025),
            ("max_lower_length", 0.001, 0.025),
            ("clump_factor", 0.0, 1.0),
            ("flyaway_ratio", 0.0, 0.1),
            ("viewport_ratio", 0.01, 1.0),
            ("melanin", 0.0, 1.0),
            ("roughness", 0.01, 1.0),
            ("ior", 1.0, 3.0),
        ):
            value = getattr(self, name)
            valid_types = (int,) if isinstance(low, int) else (int, float)
            if type(value) not in valid_types or not low <= value <= high:
                errors.append(f"hair.groom.{name} must be in [{low}, {high}]")
        if not errors:
            if self.tip_radius >= self.root_radius:
                errors.append("hair.groom.tip_radius must be smaller than root_radius")
            if self.strand_count - round(self.strand_count * self.flyaway_ratio) < self.guide_count:
                errors.append("hair.groom.strand_count must cover all guides plus flyaways")
        return errors
