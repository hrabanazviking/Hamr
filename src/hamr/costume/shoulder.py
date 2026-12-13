"""Check a registered, visible silhouette. No anatomical default or symmetry prior."""

import numpy as np

from hamr.movie.project import Record

from .schema import ShoulderArc


class ArcResult(Record):
    owner: str
    profile: str
    observed_y: list[int | None]
    signed_error_px: list[int | None]
    peak_rise_px: int | None
    max_error_px: int | None
    bend_error_px: float | None
    passed: bool


def measure_arc(arc: ShoulderArc, ids: np.ndarray, label: int) -> ArcResult:
    """Report upward displacement and deviation of the discrete chord sag.

    Never impute a missing shoulder from its neighbour or its other side.
    Compare the intended design to itself, including structured shoulders.
    """
    heights = []
    errors = []
    for x, y in arc.xy:
        start, stop = y - arc.band_px, y + arc.band_px + 1
        col = ids[start:stop, x] == label
        hits = np.flatnonzero(col)
        # A truncated top or missing owner is not a valid silhouette sample.
        top = int(hits[0]) + start if hits.size and not col[0] else None
        heights.append(top)
        errors.append(y - top if top is not None else None)
    peak = maximum = bend = None
    passed = False
    if None not in errors:
        delta = np.asarray(errors, dtype=float)
        peak = max(0, int(delta.max()))
        maximum = int(np.abs(delta).max())
        # Chord height is linear. Computing it on the residual subtracts the
        # expected bend, preserving intentional angular or puffed profiles.
        bend = max(
            float(np.abs(delta[k:-k] - (delta[2 * k :] + delta[: -2 * k]) / 2).max())
            for k in (1, 2)
        )
        passed = maximum <= arc.tolerance_px and bend <= arc.bend_tolerance_px
    return ArcResult(
        owner=arc.owner,
        profile=arc.profile,
        observed_y=heights,
        signed_error_px=errors,
        peak_rise_px=peak,
        max_error_px=maximum,
        bend_error_px=bend,
        passed=passed,
    )
