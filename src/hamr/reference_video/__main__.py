"""Command line for offline reference review."""

import argparse
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

from . import analyze


def main() -> int:
    """Print a compact result on success, or a diagnostic on stderr."""
    parser = argparse.ArgumentParser(
        prog="python -m hamr.reference_video",
        description="Extract measured timing, estimated cuts and stills from a local video.",
    )
    parser.add_argument("input", type=Path, help="Local MP4, MOV, M4V, MKV or WebM")
    parser.add_argument("output", type=Path, help="New directory for the review package")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--threshold", type=float, default=0.30, help="Scene score in (0,1], default 0.30"
    )
    mode.add_argument("--single-shot", action="store_true", help="Ignore all score changes")
    mode.add_argument(
        "--cut",
        action="append",
        metavar="SECONDS",
        help="Override estimates with a cut in seconds (decimal or fraction). Repeat in order.",
    )
    args = parser.parse_args()
    try:
        cuts = [Fraction(s) for s in args.cut] if args.cut else None
        if args.single_shot:
            cuts = []
        report = analyze(args.input, args.output, threshold=args.threshold, cuts=cuts)
    except (OSError, ValueError, ZeroDivisionError, subprocess.SubprocessError, KeyError) as exc:
        print(f"hamr.reference_video: {exc}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "analysis": str(args.output.resolve() / "analysis.json"),
                "mode": report["segmentation"]["mode"],
                "shots": len(report["shots"]),
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
