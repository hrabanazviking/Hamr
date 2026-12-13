"""
Astrally CG Production CLI.

Usage:
    astrally build spec.yaml                     # Build from spec file
    astrally build --preset anime_girl_default           # Build from preset
    astrally build --preset anime_girl_warrior --budget minimal
    astrally build spec.yaml --budget high --force-over-budget
    astrally validate spec.yaml
    astrally inspect output/avatar.vrm --targets VRCHAT
    astrally list-presets [--what character|body|all]
    astrally verify-rig avatar.vrm [--strict]
    astrally check-env
    astrally version
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from hamr.core.a11y import (
    CLIOptions,
    format_error,
    format_json_output,
    format_output,
    should_suppress_output,
)
from hamr.core.constants import BODY_PRESETS
from hamr.core.errors import HamrError
from hamr.core.presets import CHARACTER_PRESETS


def _a11y_from_args(args: argparse.Namespace) -> CLIOptions:
    """Build CLIOptions from parsed argparse Namespace."""
    return CLIOptions(
        no_color=getattr(args, "no_color", False),
        quiet=getattr(args, "quiet", False),
        json_output=getattr(args, "json", False),
        verbose=getattr(args, "verbose", False),
    )


def cmd_build(args: argparse.Namespace) -> int:
    """Build a character from a spec file or preset."""
    from hamr.core.builder import _resolve_forges
    from hamr.core.perf import MEMORY_TIERS, check_budget
    from hamr.core.pipeline import DEFAULT_BASE, BuildPipeline
    from hamr.core.portrait_spec import GENERAL
    from hamr.core.portrait_spec import resolve as resolve_portrait
    from hamr.core.presets import resolve_preset
    from hamr.core.spec import Spec

    opts = _a11y_from_args(args)

    try:
        if args.spec and args.preset:
            raise ValueError("Choose a spec file or a preset")
        if args.preset:
            spec = Spec.from_dict(resolve_preset(args.preset))
        elif args.spec:
            spec = Spec.from_yaml(args.spec)
        else:
            raise ValueError("Provide a spec file or --preset")
        portrait = spec.character.portrait
        structured = portrait and portrait.profile == GENERAL
        base = args.base or ("portrait" if structured else DEFAULT_BASE)
        if structured:
            resolve_portrait(
                spec.character.to_dict(), base, args.format or spec.character.export.format
            )
        if args.max_tex < 0:
            raise ValueError("--max-tex must be nonnegative")
    except Exception as exc:
        message = format_json_output({"success": False, "errors": [str(exc)]}, opts)
        print(message if opts.json_output else str(exc), file=sys.stderr)
        return 2

    budget = MEMORY_TIERS[args.budget]
    if args.dry_run:
        if structured:
            if opts.json_output:
                print(format_json_output({"base": base, "resolved": spec.to_dict()}, opts))
            elif not opts.quiet:
                print(f"Portrait instructions validated for {spec.character.name}")
            return 0
        config = _resolve_forges(spec.character)
        if opts.json_output:
            print(format_json_output({"name": spec.character.name, "budget": args.budget,
                                      "forges": config}, opts))
        elif not opts.quiet:
            print(f"Dry run complete — {spec.character.name}")
            print(f"Hair: {spec.character.hair.style}, {spec.character.hair.length}")
            print(f"Clothing: {len(config['clothing'])} items")
            print(f"Budget tier: {args.budget}")
            if args.force_over_budget:
                print("Force-over-budget enabled")
        return 0

    limit = args.max_tex or (0 if args.force_over_budget else budget.max_texture_resolution)
    # Native generators check the actual mesh in Blender.
    native = base in ("builtin", "portrait")
    report = None if native else check_budget(spec.character, budget, max_tex=limit or 2048)
    if report and not report.within_budget and not args.force_over_budget:
        error = f"{report.summary()}\nUse --force-over-budget to override."
        print(format_json_output({"success": False, "errors": [error]}, opts)
              if opts.json_output else error, file=sys.stderr)
        return 3

    timeout = args.timeout
    if native and not args.force_over_budget:
        timeout = min(timeout, int(budget.max_build_time_seconds))
    pipeline = BuildPipeline(blender_path=args.blender_path, blender_timeout=timeout,
                             keep_temp=args.keep_temp)
    result = pipeline.build(
        spec, args.out, format=args.format or spec.character.export.format, base_mesh=base,
        validate=not args.no_validate, max_tex=limit,
        max_triangles=0 if args.force_over_budget else budget.max_triangles,
    )

    if result.success:
        if opts.json_output:
            result_data = {
                "success": True,
                "output_path": str(result.output_path) if result.output_path else None,
                "output_size_mb": result.output_size_mb,
                "elapsed_seconds": result.elapsed,
            }
            print(format_json_output(result_data, opts))
        elif not should_suppress_output(opts):
            print(format_output(f"✓ Character built: {result.output_path}", severity="success", options=opts))
            if result.output_size_mb:
                print(f"  Size: {result.output_size_mb:.1f} MB")
            print(f"  Time: {result.elapsed:.1f}s")
            if args.verbose and result.blender_result:
                print(f"  Blender stdout: {result.blender_result.stdout[-500:]!r}")
        return 0
    else:
        if opts.json_output:
            print(format_json_output({
                "success": False,
                "errors": [str(e) for e in result.errors],
            }, opts), file=sys.stderr)
        else:
            print(format_output("✗ Build failed:", severity="error", options=opts), file=sys.stderr)
            for err in result.errors:
                print(format_output(f"  • {err}", severity="error", options=opts), file=sys.stderr)
        return 1


def cmd_variants(args: argparse.Namespace) -> int:
    """Reuse geometry to try multiple material colors in one command."""
    from hamr.export.variants import variants

    opts = _a11y_from_args(args)
    try:
        files = variants(Path(args.path), args.material, args.colors, Path(args.out))
    except (OSError, ValueError, KeyError, IndexError, AttributeError, TypeError) as exc:
        print(format_json_output({"success": False, "errors": [str(exc)]}, opts)
              if opts.json_output else str(exc), file=sys.stderr)
        return 1
    if opts.json_output:
        print(format_json_output({"outputs": [str(p) for p in files]}, opts))
    elif not opts.quiet:
        print(f"Wrote {len(files)} variants to {args.out}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    """Validate a spec without building."""
    from hamr.core.pipeline import BuildPipeline

    opts = _a11y_from_args(args)
    pipeline = BuildPipeline()
    errors = pipeline.validate_only(args.spec)

    if should_suppress_output(opts) and not opts.json_output:
        return 1 if errors else 0

    if errors:
        if opts.json_output:
            error_data = [format_error(e, opts) if isinstance(e, Exception) else {"message": str(e)} for e in errors]
            print(format_json_output({"valid": False, "errors": error_data}, opts))
        else:
            print(format_output(f"✗ {len(errors)} validation error(s):", severity="error", options=opts))
            for err in errors:
                print(format_output(f"  • {err}", severity="error", options=opts))
        return 1
    else:
        if opts.json_output:
            print(format_json_output({"valid": True}, opts))
        else:
            print(format_output("✓ Spec is valid", severity="success", options=opts))
        return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    """Inspect a VRM/GLB file for compliance."""
    from hamr.core.builder import inspect

    opts = _a11y_from_args(args)

    try:
        report = inspect(args.path, targets=args.targets)
        if opts.json_output:
            print(format_json_output(report, opts))
        else:
            print(json.dumps(report, indent=2, default=str))
        return 0
    except HamrError as e:
        if opts.json_output:
            print(format_json_output(format_error(e, opts), opts))
        else:
            print(format_output(f"✗ Inspection error: {e}", severity="error", options=opts), file=sys.stderr)
        return 1


def cmd_list_presets(args: argparse.Namespace) -> int:
    """List available presets (body + character)."""
    from hamr.core.presets import CHARACTER_PRESETS

    opts = _a11y_from_args(args)
    what = getattr(args, "what", "all")

    if opts.json_output:
        data = {}
        if what in ("all", "character"):
            data["character"] = {
                name: {"display_name": p["display_name"], "description": p["description"]}
                for name, p in CHARACTER_PRESETS.items()
            }
        if what in ("all", "body"):
            data["body"] = {
                name: {k: v for k, v in proportions.items()}
                for name, proportions in BODY_PRESETS.items()
            }
        print(format_json_output(data, opts))
        return 0

    if should_suppress_output(opts):
        return 0

    if what in ("all", "character"):
        print(format_output("Character presets:", severity="info", options=opts))
        print("-" * 60)
        for name, preset in CHARACTER_PRESETS.items():
            print(f"  {name:30s}  {preset['display_name']}")
            print(f"  {'':30s}  {preset['description']}")

    if what in ("all", "body"):
        if what == "all":
            print()
        print(format_output("Body presets:", severity="info", options=opts))
        print("-" * 60)
        for name, proportions in BODY_PRESETS.items():
            desc = ", ".join(f"{k}={v:.2f}" for k, v in proportions.items())
            print(f"  {name:20s}  {desc}")

    return 0


def cmd_verify_rig(args: argparse.Namespace) -> int:
    """Verify a VRM file's rig structure."""
    from hamr.rigs.verify import verify_vrm_rig

    opts = _a11y_from_args(args)

    vrm_path = args.path
    try:
        result = verify_vrm_rig(vrm_path)
    except FileNotFoundError:
        if opts.json_output:
            print(format_json_output(format_error(FileNotFoundError(vrm_path), opts), opts), file=sys.stderr)
        else:
            print(format_output(f"✗ File not found: {vrm_path}", severity="error", options=opts), file=sys.stderr)
        return 1
    except Exception as e:
        if opts.json_output:
            print(format_json_output(format_error(e, opts), opts), file=sys.stderr)
        else:
            print(format_output(f"✗ Error reading file: {e}", severity="error", options=opts), file=sys.stderr)
        return 1

    report = result["report"]

    if opts.json_output:
        print(format_json_output({
            "valid": result["valid"],
            "naming_issues": result.get("naming_issues", []),
            "summary": report.summary(),
        }, opts))
        return 0 if result["valid"] else 1

    if should_suppress_output(opts):
        return 0 if result["valid"] else 1

    print(report.summary())

    valid = result["valid"]

    if args.strict and result["naming_issues"]:
        print(format_output("\n⚠  Strict mode: treating naming issues as errors", severity="warning", options=opts))
        valid = False

    return 0 if valid else 1


def cmd_check_env(args: argparse.Namespace) -> int:
    """Check the build environment for readiness."""
    from hamr.core.pipeline import BuildPipeline

    opts = _a11y_from_args(args)
    pipeline = BuildPipeline(blender_path=getattr(args, "blender_path", None))
    env = pipeline.check_environment()

    blender_ok = env.get("blender_available", False)

    if opts.json_output:
        print(format_json_output(env, opts))
        return 0 if blender_ok else 1

    if should_suppress_output(opts):
        return 0 if blender_ok else 1

    print(format_output("Hamr Build Environment Check", severity="info", options=opts))
    print("=" * 40)

    print(f"  Blender:     {'✓ ' + str(env.get('blender_version', '')) if blender_ok else '✗ Not found'}")
    print(f"  Build script: {'✓ Found' if env.get('build_script') else '✗ Not found'}")
    if blender_ok:
        print(f"  {env.get('blender_path', '')}")
        print("  Built-in character supports .blend, .glb and .vrm")
        print("  Cycles Metal: " + (", ".join(env.get("metal_devices", [])) or "none detected"))
        for label, key in (("VRM Add-on", "vrm_addon"), ("MB-Lab", "mblab_addon")):
            status = {True: "installed", False: "not installed", None: "unknown"}[env.get(key)]
            print(f"  {label} (optional): {status}")
        return 0
    print("Blender not found. Install Blender.app or use --blender-path.")
    return 1


def cmd_version(args: argparse.Namespace) -> int:
    """Print version information."""
    from hamr import __author__, __version__

    opts = _a11y_from_args(args)

    if opts.json_output:
        print(format_json_output({"version": __version__, "author": __author__}, opts))
        return 0

    if should_suppress_output(opts):
        return 0

    if getattr(args, "invoked_as", "astrally") == "hamr":
        name = f"Hamr {__version__} — The Shape-Skin Engine"
    else:
        name = f"Astrally CG Production {__version__}"
    print(format_output(name, severity="info", options=opts))
    print(format_output(f"By {__author__}", severity="info", options=opts))
    return 0


def cmd_docs(args: argparse.Namespace) -> int:
    """Generate documentation files."""
    from hamr.docs.generate import generate_all

    opts = _a11y_from_args(args)
    output_dir = getattr(args, "output", "docs")
    try:
        generate_all(output_dir=output_dir)
    except Exception as e:
        if opts.json_output:
            print(format_json_output(format_error(e, opts), opts), file=sys.stderr)
        else:
            print(format_output(f"✗ Documentation generation failed: {e}", severity="error", options=opts), file=sys.stderr)
        return 1

    if not should_suppress_output(opts) and not opts.json_output:
        print(format_output(f"✓ Documentation generated in {output_dir}/", severity="success", options=opts))
    return 0


def cmd_docs_audit(args: argparse.Namespace) -> int:
    """Run accessibility and compliance audit on all hamr modules."""
    from hamr.docs.a11y_audit import audit_all_modules, format_audit_report

    opts = _a11y_from_args(args)
    results = audit_all_modules()

    if opts.json_output:
        data = []
        for r in results:
            data.append({
                "module": r.module,
                "passed": r.passed,
                "critical_count": r.critical_count,
                "warning_count": r.warning_count,
                "info_count": r.info_count,
                "issues": [
                    {
                        "function": i.function,
                        "severity": i.severity,
                        "description": i.description,
                        "suggestion": i.suggestion,
                    }
                    for i in r.issues
                ],
            })
        print(format_json_output(data, opts))
    else:
        report = format_audit_report(results)
        print(report)

    # Exit 1 if any critical issues, 0 otherwise
    total_critical = sum(r.critical_count for r in results)
    return 1 if total_critical > 0 else 0


def main(*, prog: str = "astrally") -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        prog=prog,
        description="Astrally CG Production",
    )
    parser.set_defaults(invoked_as=prog)

    # ── Global accessibility flags ───────────────────────────────────
    parser.add_argument(
        "--no-color", action="store_true",
        help="Disable ANSI color codes in output",
    )
    parser.add_argument(
        "--quiet", "-q", action="store_true",
        help="Suppress non-essential output; produce compact JSON when --json is set",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="Output results as JSON for machine consumption",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # build
    build_parser = subparsers.add_parser("build", help="Build a character from spec or preset")
    build_parser.add_argument(
        "spec", nargs="?", default=None,
        help="Path to YAML spec file (optional if --preset is used)",
    )
    build_parser.add_argument("--out", "-o", default="output/", help="Output directory")
    build_parser.add_argument("--format", "-f", choices=["vrm1", "vrm", "glb", "blend"], help="Override the spec format (default vrm1)")
    build_parser.add_argument(
        "--base", "-b", help="Base mesh (.vrm, .fbx, .glb, .obj), builtin, portrait or mblab"
    )
    build_parser.add_argument("--no-validate", action="store_true", help="Skip validation")
    build_parser.add_argument(
        "--preset", "-p", default=None,
        choices=list(CHARACTER_PRESETS.keys()),
        help="Apply a character preset before building",
    )
    build_parser.add_argument(
        "--budget", "-B", default="balanced",
        choices=["minimal", "balanced", "high"],
        help="Performance budget tier (default: balanced)",
    )
    build_parser.add_argument(
        "--force-over-budget",
        action="store_true",
        help="Force build even if spec exceeds performance budget",
    )
    build_parser.add_argument("--dry-run", action="store_true", help="Resolve spec and forges without launching Blender")
    build_parser.add_argument("--verbose", "-v", action="store_true", help="Verbose output with forge details")
    build_parser.add_argument("--keep-temp", action="store_true", help="Keep temp files (debug)")
    build_parser.add_argument("--max-tex", type=int, default=0, help="Texture cap in pixels (defaults to budget limit)")
    build_parser.add_argument("--timeout", type=int, default=600, help="Blender timeout in seconds")
    build_parser.add_argument("--blender-path", default=None, help="Blender executable or macOS .app")
    build_parser.set_defaults(func=cmd_build)

    variants = subparsers.add_parser("variants", help="Try material colors on a GLB or VRM")
    variants.add_argument("path", help="Existing .glb or .vrm")
    variants.add_argument("material", help="Exact name, e.g. Hair, Iris, Outfit")
    variants.add_argument("colors", nargs="+", help="RGB swatches, e.g. 8246FA 009C90")
    variants.add_argument("--out", "-o", default="output/", help="Directory for new variants")
    variants.set_defaults(func=cmd_variants)

    # validate
    validate_parser = subparsers.add_parser("validate", help="Validate spec without building")
    validate_parser.add_argument("spec", help="Path to YAML spec file")
    validate_parser.set_defaults(func=cmd_validate)

    # inspect
    inspect_parser = subparsers.add_parser("inspect", help="Inspect VRM/GLB compliance")
    inspect_parser.add_argument("path", help="Path to VRM/GLB file")
    inspect_parser.add_argument("--targets", "-t", nargs="+", default=["VRCHAT"])
    inspect_parser.set_defaults(func=cmd_inspect)

    # list-presets
    list_presets_parser = subparsers.add_parser("list-presets", help="List available presets")
    list_presets_parser.add_argument(
        "--what", "-w",
        choices=["all", "character", "body"],
        default="all",
        help="Which presets to list: all, character, or body (default: all)",
    )
    list_presets_parser.set_defaults(func=cmd_list_presets)

    # verify-rig
    verify_rig_parser = subparsers.add_parser(
        "verify-rig",
        help="Verify VRM rig completeness and bone hierarchy",
    )
    verify_rig_parser.add_argument("path", help="Path to VRM file to verify")
    verify_rig_parser.add_argument(
        "--strict", action="store_true",
        help="Treat naming issues as errors",
    )
    verify_rig_parser.set_defaults(func=cmd_verify_rig)

    # check-env
    env_parser = subparsers.add_parser("check-env", help="Check build environment")
    env_parser.add_argument("--blender-path", help="Blender executable or macOS .app")
    env_parser.set_defaults(func=cmd_check_env)

    # version
    subparsers.add_parser("version", help="Print version").set_defaults(func=cmd_version)

    # docs generate
    docs_parser = subparsers.add_parser("docs", help="Generate documentation")
    docs_sub = docs_parser.add_subparsers(dest="docs_command", help="Documentation commands")
    docs_gen = docs_sub.add_parser("generate", help="Generate all documentation files")
    docs_gen.add_argument("--output", "-o", default="docs", help="Output directory for generated docs")
    docs_gen.set_defaults(func=cmd_docs)

    # docs audit
    docs_audit = docs_sub.add_parser("audit", help="Run accessibility and compliance audit")
    docs_audit.set_defaults(func=cmd_docs_audit)

    from hamr.costume.cli import register as register_costume
    from hamr.detail.cli import register as register_detail
    from hamr.direct.cli import register as register_direct
    from hamr.eyes.cli import register as register_eyes
    from hamr.master.cli import register as register_master

    register_costume(subparsers)
    register_master(subparsers)
    register_detail(subparsers)
    register_direct(subparsers)
    register_eyes(subparsers)
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    return int(args.func(args))


def legacy_main() -> int:
    """Preserve the previous executable for existing scripts."""
    return main(prog="hamr")


if __name__ == "__main__":
    sys.exit(main())