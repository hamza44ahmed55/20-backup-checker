"""Compare two fingerprints and name every difference.

The answer a person wants after a backup is not "here are two JSON files". It is
four short lists: what arrived, what went missing, what changed, and what moved
from one place to another without changing at all. That last one is the one no
file manager will tell you, and it is why the digest is worth the reading: a file
that disappeared from one path and appeared at another with the same bytes was
not lost, it was renamed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .manifest import Entry, Manifest


@dataclass
class Diff:
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    touched: list[str] = field(default_factory=list)
    moved: list[tuple[str, str]] = field(default_factory=list)
    unreadable: list[tuple[str, str]] = field(default_factory=list)
    unverified: list[str] = field(default_factory=list)
    unstable: list[str] = field(default_factory=list)
    same: int = 0

    def is_clean(self) -> bool:
        """True when the copy holds everything the original held, unchanged.

        A file that changed while it was being read is not clean: the check does
        not know what its bytes are, so it cannot say the copy matches.
        """
        return not (self.added or self.removed or self.changed or self.moved or self.unreadable or self.unstable)

    def counts(self) -> dict[str, int]:
        return {
            "same": self.same,
            "added": len(self.added),
            "removed": len(self.removed),
            "changed": len(self.changed),
            "touched": len(self.touched),
            "moved": len(self.moved),
            "unreadable": len(self.unreadable),
            "unverified": len(self.unverified),
            "unstable": len(self.unstable),
        }


def compare(before: Manifest, after: Manifest) -> Diff:
    """Name every difference between two manifests, old first."""
    old = before.index()
    new = after.index()
    diff = Diff()
    for path in sorted(set(old) | set(new)):
        was = old.get(path)
        now = new.get(path)
        if now is not None and now.kind == "error":
            diff.unreadable.append((path, now.error or "unreadable"))
            continue
        if was is None:
            diff.added.append(path)
            continue
        if now is None:
            if under_error(path, new):
                diff.unreadable.append((path, "inside a folder that could not be opened"))
            else:
                diff.removed.append(path)
            continue
        if was.kind != now.kind:
            diff.changed.append(path)
            continue
        if now.kind == "file":
            if now.unstable or was.unstable:
                diff.unstable.append(path)
            elif was.digest and now.digest:
                if was.digest != now.digest:
                    diff.changed.append(path)
                elif now.unverified or was.unverified:
                    diff.unverified.append(path)
                    diff.same += 1
                elif was.mtime_ns != now.mtime_ns:
                    diff.touched.append(path)
                    diff.same += 1
                else:
                    diff.same += 1
            elif (was.size or 0) != (now.size or 0):
                diff.changed.append(path)
            else:
                diff.unverified.append(path)
                diff.same += 1
        elif now.kind == "symlink":
            if was.target != now.target:
                diff.changed.append(path)
            else:
                diff.same += 1
        else:
            diff.same += 1
    pair_moves(diff, old, new)
    return diff


def under_error(path: str, entries: dict[str, Entry]) -> bool:
    """True when a folder above this path could not be opened.

    A folder that refuses to be listed tells the check nothing about what is
    inside it. Reporting its files as missing would be a guess dressed as an
    answer, so they are reported as unreadable instead.
    """
    parts = path.split("/")
    for depth in range(1, len(parts)):
        ancestor = entries.get("/".join(parts[:depth]))
        if ancestor is not None and ancestor.kind == "error":
            return True
    return False


def pair_moves(diff: Diff, old: dict[str, Entry], new: dict[str, Entry]) -> None:
    """Turn a removed path and an added path with the same bytes into one move.

    Only content that appears exactly once on each side is paired. With two
    identical files gone and one arrived, calling it a move would be a guess, and
    a report that guesses is worse than a report that lists a removal and an
    addition and lets the person decide.
    """
    gone: dict[str, list[str]] = {}
    for path in diff.removed:
        entry = old[path]
        if entry.kind == "file" and entry.digest and not entry.unstable:
            gone.setdefault(entry.digest, []).append(path)
    arrived: dict[str, list[str]] = {}
    for path in diff.added:
        entry = new[path]
        if entry.kind == "file" and entry.digest and not entry.unstable:
            arrived.setdefault(entry.digest, []).append(path)
    moves: list[tuple[str, str]] = []
    for digest, sources in gone.items():
        targets = arrived.get(digest, [])
        if len(sources) != 1 or len(targets) != 1:
            continue
        moves.append((sources[0], targets[0]))
    for source, target in sorted(moves):
        diff.moved.append((source, target))
        diff.removed.remove(source)
        diff.added.remove(target)
    diff.moved.sort()
