"""Write the difference as something a person can read on a phone."""

from __future__ import annotations

from .compare import Diff
from .manifest import Manifest


def human_size(size: int | None) -> str:
    if size is None:
        return "?"
    if size < 1024:
        return f"{size} B"
    units = ["KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        value /= 1024.0
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}"
    return f"{size} B"


def counts_line(diff: Diff) -> str:
    counts = diff.counts()
    parts = [
        f"{counts['same']} unchanged",
        f"{counts['added']} added",
        f"{counts['removed']} missing",
        f"{counts['changed']} changed",
    ]
    if counts["moved"]:
        parts.append(f"{counts['moved']} moved")
    if counts["unreadable"]:
        parts.append(f"{counts['unreadable']} unreadable")
    return " · ".join(parts)


def render(diff: Diff, before: Manifest, after: Manifest, limit: int = 40) -> str:
    lines: list[str] = [counts_line(diff), ""]
    old_files = {entry.path: entry for entry in before.entries if entry.kind == "file"}
    new_files = {entry.path: entry for entry in after.entries if entry.kind == "file"}
    matched = 0
    verified = 0
    for path, entry in old_files.items():
        other = new_files.get(path)
        if other is not None and entry.digest and entry.digest == other.digest:
            matched += 1
            if not other.unverified:
                verified += 1
    total = len(old_files)
    assumed = matched - verified
    if not total:
        lines.append("The earlier fingerprint listed no files at all.")
    elif assumed:
        lines.append(
            f"The copy holds {matched} of the {total} files the earlier fingerprint listed; "
            f"{verified} were read again this run and {assumed} were taken on size and modification time alone."
        )
    else:
        lines.append(f"The copy holds {matched} of the {total} files the earlier fingerprint listed, byte for byte.")
    lines.append("")
    lines.extend(_section("Added, and not in the earlier fingerprint", diff.added, limit))
    lines.extend(_section("Missing, and was in the earlier fingerprint", diff.removed, limit))
    if diff.changed:
        lines.append("Changed content:")
        for path in diff.changed[:limit]:
            was = next((entry for entry in before.entries if entry.path == path), None)
            now = next((entry for entry in after.entries if entry.path == path), None)
            if was is not None and now is not None and was.kind == "file" and now.kind == "file":
                lines.append(f"  {path}  ({human_size(was.size)} → {human_size(now.size)})")
            else:
                lines.append(f"  {path}")
        lines.extend(_more(diff.changed, limit))
        lines.append("")
    if diff.moved:
        lines.append("Moved: the same bytes, at a different path:")
        for source, target in diff.moved[:limit]:
            lines.append(f"  {source} → {target}")
        lines.extend(_more(diff.moved, limit))
        lines.append("")
    if diff.unreadable:
        lines.append("Could not be read:")
        for path, why in diff.unreadable[:limit]:
            lines.append(f"  {path}  ({why})")
        lines.extend(_more(diff.unreadable, limit))
        lines.append("")
    if diff.touched:
        lines.append("Only the timestamp changed, the bytes did not:")
        for path in diff.touched[:limit]:
            lines.append(f"  {path}")
        lines.extend(_more(diff.touched, limit))
        lines.append("")
    if diff.unverified:
        lines.append("Not read this time: same size and same timestamp as before, so the earlier digest was kept:")
        for path in diff.unverified[:limit]:
            lines.append(f"  {path}")
        lines.extend(_more(diff.unverified, limit))
        lines.append("  Run again with --deep to read every byte.")
        lines.append("")
    if diff.unstable:
        lines.append("Changed while being read, so the digest may describe neither the old bytes nor the new ones:")
        for path in diff.unstable[:limit]:
            lines.append(f"  {path}")
        lines.extend(_more(diff.unstable, limit))
        lines.append("")
    if diff.is_clean():
        lines.append("Nothing is missing and nothing changed.")
    return "\n".join(lines).rstrip() + "\n"


def _section(title: str, paths: list[str], limit: int) -> list[str]:
    if not paths:
        return []
    lines = [f"{title}:"]
    lines.extend(f"  {path}" for path in paths[:limit])
    lines.extend(_more(paths, limit))
    lines.append("")
    return lines


def _more(items: list, limit: int) -> list[str]:
    if len(items) <= limit:
        return []
    return [f"  … and {len(items) - limit} more"]
