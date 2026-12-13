"""Partition a presentation timeline using exact stream ticks."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from fractions import Fraction
from typing import Any


@dataclass(frozen=True)
class Timeline:
    """Absolute PTS of every decoded frame followed by an exclusive end tick."""

    pts: list[int]
    tick: Fraction
    end_source: str

    def __post_init__(self) -> None:
        if (
            self.tick <= 0
            or len(self.pts) < 2
            or any(a >= b for a, b in zip(self.pts, self.pts[1:], strict=False))
        ):
            raise ValueError("Expected video with strictly increasing presentation times")

    def seconds(self, index: int) -> float:
        """Seconds since the first displayed frame."""
        return float((self.pts[index] - self.pts[0]) * self.tick)

    def manual(self, seconds: list[Fraction]) -> list[int]:
        """Snap each cut to the first presentation at or after the requested time."""
        cuts: list[int] = []
        for value in seconds:
            frame = bisect_left(self.pts, self.pts[0] + value / self.tick)
            if frame <= (cuts[-1] if cuts else 0) or frame >= len(self.pts) - 1:
                raise ValueError("Cuts must increase and land on distinct interior frames")
            cuts.append(frame)
        return cuts

    def shots(self, cuts: list[int]) -> list[dict[str, Any]]:
        """Select the frame on screen at each midpoint, including for VFR sources."""
        result: list[dict[str, Any]] = []
        start = 0
        for end in [*cuts, len(self.pts) - 1]:
            midpoint = (self.pts[start] + self.pts[end]) // 2
            mid = bisect_right(self.pts, midpoint, start, end) - 1
            samples = {}
            for role, index in (("first", start), ("mid", mid), ("last", end - 1)):
                samples[role] = {
                    "frame": index,
                    "pts": self.pts[index],
                    "time_s": self.seconds(index),
                    "path": f"stills/frame-{index:07d}.png",
                }
            result.append(
                {
                    "id": f"s{len(result) + 1:03d}",
                    "start_frame": start,
                    "end_frame": end,
                    "start_pts": self.pts[start],
                    "end_pts": self.pts[end],
                    "start_s": self.seconds(start),
                    "end_s": self.seconds(end),
                    "samples": samples,
                }
            )
            start = end
        return result


def estimate(scores: list[float], threshold: float) -> list[int]:
    """Return candidate edit frames using FFmpeg's reported scene scores."""
    if not 0 < threshold <= 1:
        raise ValueError("Scene threshold must be greater than 0 and at most 1")
    return [i for i, score in enumerate(scores) if i and score >= threshold]
