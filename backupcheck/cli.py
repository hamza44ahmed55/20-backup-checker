"""The command line: fingerprint a folder, then check a copy against it."""

from __future__ import annotations

import argparse
import json
import sys

from . import manifest as manifests
from .compare import compare
from .report import render

EXIT_CLEAN = 0
EXIT_DIFFERENT = 1
EXIT_PROBLEM = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="backup-checker",
        description="Fingerprint a folder, then prove whether a copy of it holds the same files.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    snapshot = sub.add_parser("snapshot", help="fingerprint a folder and write the manifest")
    snapshot.add_argument("folder")
    snapshot.add_argument("--out", required=True, help="where to write the manifest")
    snapshot.add_argument("--exclude", action="append", default=[], metavar="PATTERN")
    snapshot.add_argument("--follow-symlinks", action="store_true")

    check = sub.add_parser("check", help="compare a folder against a manifest and name every difference")
    check.add_argument("folder")
    check.add_argument("--against", required=True, help="the manifest written by snapshot")
    check.add_argument("--deep", action="store_true", help="read every byte again instead of trusting size and time")
    check.add_argument("--exclude", action="append", default=[], metavar="PATTERN")
    check.add_argument("--follow-symlinks", action="store_true")
    check.add_argument("--json", action="store_true")

    duplicates = sub.add_parser("duplicates", help="list files in a manifest that hold the same bytes")
    duplicates.add_argument("manifest")
    duplicates.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "snapshot":
            return _snapshot(args)
        if args.command == "check":
            return _check(args)
        if args.command == "duplicates":
            return _duplicates(args)
    except manifests.ManifestError as exc:
        print(f"backup-checker: {exc}", file=sys.stderr)
        return EXIT_PROBLEM
    except OSError as exc:
        print(f"backup-checker: {manifests.reason(exc)}", file=sys.stderr)
        return EXIT_PROBLEM
    parser.error("unknown command")
    return EXIT_PROBLEM


def _snapshot(args: argparse.Namespace) -> int:
    manifest = manifests.scan(
        args.folder,
        exclude=tuple(args.exclude),
        follow_symlinks=args.follow_symlinks,
    )
    manifests.save(manifest, args.out)
    files = len(manifest.files())
    broken = [entry for entry in manifest.entries if entry.kind == "error"]
    print(f"Fingerprinted {files} files and {len(manifest.entries) - files} other paths into {args.out}.")
    if broken:
        print(f"{len(broken)} paths could not be read:", file=sys.stderr)
        for entry in broken[:20]:
            print(f"  {entry.path}  ({entry.error})", file=sys.stderr)
        return EXIT_PROBLEM
    return EXIT_CLEAN


def _check(args: argparse.Namespace) -> int:
    before = manifests.load(args.against)
    after = manifests.scan(
        args.folder,
        deep=args.deep,
        previous=None if args.deep else before,
        exclude=tuple(args.exclude),
        follow_symlinks=args.follow_symlinks,
    )
    diff = compare(before, after)
    if args.json:
        payload = diff.counts()
        files_before = {entry.path: entry for entry in before.entries if entry.kind == "file"}
        files_after = {entry.path: entry for entry in after.entries if entry.kind == "file"}
        matched = [
            path
            for path, entry in files_before.items()
            if entry.digest and path in files_after and files_after[path].digest == entry.digest
        ]
        payload["holds"] = {
            "matched": len(matched),
            "total": len(files_before),
            "verified": len([path for path in matched if not files_after[path].unverified]),
        }
        payload["added"] = diff.added
        payload["removed"] = diff.removed
        payload["changed"] = diff.changed
        payload["touched"] = diff.touched
        payload["moved"] = [{"from": source, "to": target} for source, target in diff.moved]
        payload["unreadable"] = [{"path": path, "reason": why} for path, why in diff.unreadable]
        payload["unverified"] = diff.unverified
        payload["unstable"] = diff.unstable
        payload["clean"] = diff.is_clean()
        print(json.dumps(payload, ensure_ascii=False, indent=1))
    else:
        print(render(diff, before, after), end="")
    if diff.unreadable or diff.unstable:
        return EXIT_PROBLEM
    return EXIT_CLEAN if diff.is_clean() else EXIT_DIFFERENT


def _duplicates(args: argparse.Namespace) -> int:
    manifest = manifests.load(args.manifest)
    groups: dict[str, list[str]] = {}
    for entry in manifest.files():
        if entry.digest:
            groups.setdefault(entry.digest, []).append(entry.path)
    repeated = {digest: paths for digest, paths in groups.items() if len(paths) > 1}
    sizes = {entry.path: entry.size for entry in manifest.files()}
    wasted = 0
    for digest, paths in repeated.items():
        wasted += (len(paths) - 1) * (sizes.get(paths[0]) or 0)
    if args.json:
        print(
            json.dumps(
                {
                    "groups": [{"digest": digest, "paths": paths} for digest, paths in sorted(repeated.items())],
                    "wasted_bytes": wasted,
                },
                ensure_ascii=False,
                indent=1,
            )
        )
        return EXIT_CLEAN
    if not repeated:
        print("No two files hold the same bytes.")
        return EXIT_CLEAN
    print(f"{len(repeated)} lots of files hold the same bytes; {wasted} bytes are spent on copies.")
    for digest, paths in sorted(repeated.items(), key=lambda item: -len(item[1])):
        print(f"  {digest[:12]}:")
        for path in paths:
            print(f"    {path}")
    return EXIT_CLEAN
