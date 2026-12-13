"""Small data-only writer for direct Metal poses, independent of bpy and the GPU."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from hamr.movie.project import sha256

from .shot import HEADER, mesh


def write_pose(path: Path, positions, triangles, normals, colors) -> str:
    """Write XYZ, triangle+role and per-corner normal / display RGB arrays. Return the pin."""
    p = np.asarray(positions, dtype="<f4")
    faces = np.asarray(triangles)
    count = len(faces)
    if (
        path.suffix != ".astrmesh"
        or p.ndim != 2
        or p.shape[1] != 3
        or faces.shape != (count, 4)
        or faces.dtype.kind not in "iu"
        or not 0 < count <= 1500000
        or not 0 < len(p) <= 2500000
        or faces.min() < 0
        or faces.max() > 2**32 - 1
    ):
        raise ValueError("expected .astrmesh, Nx3 positions and Tx4 integer triangles")
    with TemporaryDirectory(dir=path.parent) as folder:
        tmp = Path(folder) / "pose"
        with tmp.open("xb") as f:
            f.write(HEADER.pack(b"ASTRM01\0", len(p), count))
            p.tofile(f)
            faces.astype("<u4").tofile(f)
            corners = np.ones((count, 3, 4), dtype="<f4")
            for array in (normals, colors):
                if np.shape(array) != (count, 3, 3):
                    raise ValueError("need one normal and one RGB color per triangle corner")
                corners[:, :, :3] = array
                corners.tofile(f)
        mesh(tmp)
        os.link(tmp, path)
    return sha256(path)
