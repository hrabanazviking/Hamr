"""Small geometry QA primitives for manually traced contours and rendered ID passes.

Use a single frozen similarity transform per view across all candidates. Results
are expressed in the trace coordinate system. No image model or network required.
"""

import numpy as np


def sample_lines(lines):
    """Sample every defined polyline at approximately one-pixel intervals."""
    parts = []
    for line in lines:
        points = np.asarray(line, dtype=float)
        if (
            points.ndim != 2
            or points.shape[1] != 2
            or len(points) < 2
            or not np.isfinite(points).all()
        ):
            raise ValueError("Expected a finite 2-D polyline with at least two points")
        for a, b in zip(points, points[1:], strict=False):
            parts.append(np.linspace(a, b, max(1, round(np.linalg.norm(b - a))), endpoint=False))
        parts.append(points[-1:])
    if not parts:
        raise ValueError("Empty target")
    return np.concatenate(parts)


def dilate(mask):
    padded = np.pad(mask, 1, mode="constant")
    h, w = mask.shape
    return np.logical_or.reduce([padded[y : y + h, x : x + w] for y in range(3) for x in range(3)])


def contour(mask, exclude=None):
    """Foreground boundary, with optional exclusions such as an adjacent iris."""
    edge = mask & dilate(~mask)
    if exclude is not None:
        edge &= ~dilate(exclude)
    return np.argwhere(edge)[:, ::-1] + 0.5


def _distance(a, b):
    # Stream both axes for large eye and hair masks. An absent contour cannot pass.
    if not len(a) or not len(b):
        raise ValueError("Missing contour")
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError("Non-finite contour")
    result = []
    for i in range(0, len(a), 256):
        p = a[i : i + 256]
        best = np.full(len(p), np.inf)
        for j in range(0, len(b), 2048):
            q = b[j : j + 2048]
            dd = (p[:, 0, None] - q[:, 0]) ** 2 + (p[:, 1, None] - q[:, 1]) ** 2
            best = np.minimum(best, dd.min(axis=1))
        result.extend(np.sqrt(best))
    return np.asarray(result)


def trace_distance(lines, boundary, margin=12):
    """Mean and 90th percentile trace-to-visible-edge, plus a local reverse statistic."""
    p = sample_lines(lines)
    low, high = p.min(0) - margin, p.max(0) + margin
    q = boundary[((boundary >= low) & (boundary <= high)).all(axis=1)]
    dist = _distance(p, q)
    reverse = _distance(q, p)
    return dict(
        mean=float(dist.mean()),
        p90=float(np.percentile(dist, 90)),
        n=len(p),
        reverse=float(reverse.mean()),
        within5=float(np.mean(dist <= 5)),
    )


def coverage(mask, points, radius=2):
    """Sample the foreground fraction around signed probes in image coordinates."""
    result = []
    if not isinstance(radius, int) or not 0 <= radius <= 32:
        raise ValueError("Expected a radius from 0 to 32")
    for x, y, expected in points:
        x, y = int(np.floor(x)), int(np.floor(y))
        if expected not in (0, 1) or not (
            radius <= x < mask.shape[1] - radius and radius <= y < mask.shape[0] - radius
        ):
            raise ValueError("Invalid expected value or probe outside image")
        area = mask[y - radius : y + radius + 1, x - radius : x + radius + 1]
        result.append(
            dict(
                x=x,
                y=y,
                want=int(expected),
                fraction=float(area.mean()),
                match=bool((area.mean() > 0.5) == bool(expected)),
            )
        )
    return result


def crossing(front, back, tolerance=1e-5):
    """Check the depth order of two surfaces on registered orthographic rays.

    Distances increase away from the camera. Use NaN for misses. A probe with
    no common visible sample supplies no evidence for the desired ordering.
    """
    a, b = np.asarray(front, float), np.asarray(back, float)
    if a.shape != b.shape or not np.isfinite(tolerance) or tolerance < 0:
        raise ValueError("Expected matching ray grids and a nonnegative tolerance")
    overlap = np.isfinite(a) & np.isfinite(b)
    distances = b[overlap] - a[overlap]
    count = int(overlap.sum())
    return dict(
        samples=count,
        front=int((distances > tolerance).sum()),
        min_margin=float(distances.min()) if count else None,
        mean_margin=float(distances.mean()) if count else None,
        ordered=bool(count and (distances > tolerance).all()),
    )
