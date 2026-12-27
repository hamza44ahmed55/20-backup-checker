"""Fingerprint a folder tree, and write the fingerprint down.

A backup answers one question: does the copy hold the same files as the
original? Nobody can answer that by looking, because a copy that dropped a
thousand photos still opens, still shows folders, and still looks finished. So
the tree is fingerprinted: for every path, its size, its modification time, and
the SHA-256 of its bytes. Two trees hold the same file when those agree.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import stat as stat_module
import tempfile
import time
from dataclasses import dataclass, field

FORMAT = "backupcheck/1"
ALGORITHM = "sha256"
CHUNK = 1 << 20
KINDS = ("file", "dir", "symlink", "special", "error")


class ManifestError(Exception):
    """A manifest, or the folder being read, is not what the tool needs."""


@dataclass
class Entry:
    path: str
    kind: str
    size: int | None = None
    mtime_ns: int | None = None
    digest: str | None = None
    target: str | None = None
    error: str | None = None
    unverified: bool = False
    unstable: bool = False

    def to_dict(self) -> dict:
        out: dict = {"path": self.path, "kind": self.kind}
        if self.size is not None:
            out["size"] = self.size
        if self.mtime_ns is not None:
            out["mtime_ns"] = self.mtime_ns
        if self.digest is not None:
            out["digest"] = self.digest
        if self.target is not None:
            out["target"] = self.target
        if self.error is not None:
            out["error"] = self.error
        if self.unverified:
            out["unverified"] = True
        if self.unstable:
            out["unstable"] = True
        return out

    @classmethod
    def from_dict(cls, data: object) -> "Entry":
        if not isinstance(data, dict):
            raise ManifestError("an entry is not an object")
        path = data.get("path")
        kind = data.get("kind")
        if not isinstance(path, str) or not path:
            raise ManifestError("an entry has no path")
        if path.startswith("/") or ".." in path.split("/"):
            raise ManifestError(f"entry path escapes the folder: {path!r}")
        if kind not in KINDS:
            raise ManifestError(f"entry {path!r} has an unknown kind {kind!r}")
        size = data.get("size")
        if size is not None and (not isinstance(size, int) or size < 0):
            raise ManifestError(f"entry {path!r} has a bad size")
        mtime_ns = data.get("mtime_ns")
        if mtime_ns is not None and not isinstance(mtime_ns, int):
            raise ManifestError(f"entry {path!r} has a bad modification time")
        digest = data.get("digest")
        if digest is not None:
            if not isinstance(digest, str) or len(digest) != 64:
                raise ManifestError(f"entry {path!r} has a bad digest")
            try:
                int(digest, 16)
            except ValueError:
                raise ManifestError(f"entry {path!r} has a bad digest") from None
        target = data.get("target")
        if target is not None and not isinstance(target, str):
            raise ManifestError(f"entry {path!r} has a bad link target")
        error = data.get("error")
        if error is not None and not isinstance(error, str):
            raise ManifestError(f"entry {path!r} has a bad error message")
        return cls(
            path=path,
            kind=kind,
            size=size,
            mtime_ns=mtime_ns,
            digest=digest,
            target=target,
            error=error,
            unverified=bool(data.get("unverified")),
            unstable=bool(data.get("unstable")),
        )


@dataclass
class Manifest:
    root: str
    entries: list[Entry] = field(default_factory=list)
    created_at: str = ""
    format: str = FORMAT
    algorithm: str = ALGORITHM

    def index(self) -> dict[str, Entry]:
        return {entry.path: entry for entry in self.entries}

    def files(self) -> list[Entry]:
        return [entry for entry in self.entries if entry.kind == "file"]

    def to_dict(self) -> dict:
        return {
            "format": self.format,
            "algorithm": self.algorithm,
            "root": self.root,
            "created_at": self.created_at,
            "entries": [entry.to_dict() for entry in self.entries],
        }

    @classmethod
    def from_dict(cls, data: object) -> "Manifest":
        if not isinstance(data, dict):
            raise ManifestError("a manifest is not an object")
        fmt = data.get("format")
        if not isinstance(fmt, str) or not fmt.startswith("backupcheck/"):
            raise ManifestError("this file is not a backup-checker manifest")
        if fmt != FORMAT:
            raise ManifestError(f"this manifest is written in format {fmt}, and this version reads {FORMAT}")
        algorithm = data.get("algorithm", ALGORITHM)
        if algorithm != ALGORITHM:
            raise ManifestError(f"unsupported hash {algorithm!r}; this tool writes {ALGORITHM}")
        entries = data.get("entries")
        if not isinstance(entries, list):
            raise ManifestError("the manifest has no entries")
        parsed = [Entry.from_dict(item) for item in entries]
        seen: set[str] = set()
        for entry in parsed:
            if entry.path in seen:
                raise ManifestError(f"the manifest lists {entry.path!r} twice")
            seen.add(entry.path)
        parsed.sort(key=lambda entry: entry.path)
        root = data.get("root")
        created_at = data.get("created_at")
        return cls(
            root=root if isinstance(root, str) else "",
            entries=parsed,
            created_at=created_at if isinstance(created_at, str) else "",
            format=fmt,
            algorithm=algorithm,
        )


def hash_file(path: str, chunk: int = CHUNK) -> str:
    """The SHA-256 of a file's bytes, read in chunks so a big file stays cheap."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def save(manifest: Manifest, path: str) -> None:
    """Write the manifest so a crash leaves either the old file or the new one."""
    folder = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(folder, exist_ok=True)
    handle, temp_path = tempfile.mkstemp(prefix=".manifest-", dir=folder)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", errors="surrogateescape") as out:
            json.dump(manifest.to_dict(), out, ensure_ascii=False, indent=1, sort_keys=True)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp_path, path)
    except BaseException:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def load(path: str) -> Manifest:
    try:
        with open(path, encoding="utf-8", errors="surrogateescape") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        raise ManifestError(f"no manifest at {path}") from None
    except json.JSONDecodeError as exc:
        raise ManifestError(f"{path} is not valid JSON: {exc}") from None
    except IsADirectoryError:
        raise ManifestError(f"{path} is a folder, not a manifest") from None
    except OSError as exc:
        raise ManifestError(f"{path} could not be read: {reason(exc)}") from None
    except UnicodeDecodeError:
        raise ManifestError(f"{path} is not text this tool can read") from None
    return Manifest.from_dict(data)


def scan(
    root: str,
    *,
    deep: bool = True,
    follow_symlinks: bool = False,
    previous: Manifest | None = None,
    exclude: tuple[str, ...] = (),
) -> Manifest:
    """Fingerprint every path under `root`.

    With `deep=False` and a `previous` manifest, a file whose size and
    modification time are unchanged keeps the digest it had before, and is
    marked unverified: it was not read this time. That is the difference between
    a check that takes seconds and one that reads every byte again.
    """
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        raise ManifestError(f"not a folder: {root}")
    old = previous.index() if previous is not None else {}
    entries: list[Entry] = []
    stack: list[tuple[str, str]] = [("", root)]
    visited: set[str] = {os.path.realpath(root)}
    while stack:
        relative_dir, absolute_dir = stack.pop()
        try:
            names = sorted(os.listdir(absolute_dir))
        except OSError as exc:
            mark_error(entries, relative_dir or ".", reason(exc))
            continue
        for name in names:
            relative = f"{relative_dir}/{name}" if relative_dir else name
            if excluded(relative, exclude):
                continue
            absolute = os.path.join(absolute_dir, name)
            try:
                info = os.lstat(absolute)
            except OSError as exc:
                entries.append(Entry(relative, "error", error=reason(exc)))
                continue
            if stat_module.S_ISLNK(info.st_mode):
                try:
                    target = os.readlink(absolute)
                except OSError as exc:
                    entries.append(Entry(relative, "error", error=reason(exc)))
                    continue
                entries.append(Entry(relative, "symlink", target=target))
                if follow_symlinks:
                    real = os.path.realpath(absolute)
                    if os.path.isdir(real) and real not in visited:
                        visited.add(real)
                        stack.append((relative, absolute))
                continue
            if stat_module.S_ISDIR(info.st_mode):
                entries.append(Entry(relative, "dir", mtime_ns=info.st_mtime_ns))
                stack.append((relative, absolute))
                continue
            if not stat_module.S_ISREG(info.st_mode):
                entries.append(Entry(relative, "special", mtime_ns=info.st_mtime_ns))
                continue
            entries.append(_file_entry(relative, absolute, info, deep=deep, old=old.get(relative)))
    entries.sort(key=lambda entry: entry.path)
    return Manifest(root=root, entries=entries, created_at=timestamp())


def mark_error(entries: list[Entry], path: str, why: str) -> None:
    """Record a path that could not be read, replacing a folder already listed.

    A folder is listed before it is opened, so a folder that refuses to open is
    already in the manifest as a folder. Leaving both entries would put the same
    path in the file twice, and a manifest that cannot be read back is worse than
    one that admits the folder was not opened.
    """
    for entry in entries:
        if entry.path == path:
            entry.kind = "error"
            entry.error = why
            entry.mtime_ns = None
            return
    entries.append(Entry(path, "error", error=why))


def _file_entry(relative: str, absolute: str, info: os.stat_result, *, deep: bool, old: Entry | None) -> Entry:
    if (
        not deep
        and old is not None
        and old.kind == "file"
        and old.digest
        and not old.unstable
        and old.size == info.st_size
        and old.mtime_ns == info.st_mtime_ns
    ):
        return Entry(
            relative,
            "file",
            size=info.st_size,
            mtime_ns=info.st_mtime_ns,
            digest=old.digest,
            unverified=True,
        )
    try:
        digest, size, mtime_ns, stable = digest_settled(absolute)
    except OSError as exc:
        return Entry(relative, "error", size=info.st_size, error=reason(exc))
    return Entry(relative, "file", size=size, mtime_ns=mtime_ns, digest=digest, unstable=not stable)


def digest_settled(path: str) -> tuple[str, int, int, bool]:
    """Hash a file, and say whether it held still while it was being read.

    A file can be written while it is being read, and then the digest describes
    neither the old bytes nor the new ones. So the size and modification time are
    taken before and after; when they disagree the read is tried once more, and a
    file that will not settle is reported as unstable instead of trusted.
    """
    last = ("", 0, 0)
    for _ in range(2):
        before = os.stat(path)
        digest = hash_file(path)
        after = os.stat(path)
        last = (digest, after.st_size, after.st_mtime_ns)
        if (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns):
            return digest, after.st_size, after.st_mtime_ns, True
    digest, size, mtime_ns = last
    return digest, size, mtime_ns, False


def excluded(relative: str, patterns: tuple[str, ...]) -> bool:
    for pattern in patterns:
        if fnmatch.fnmatch(relative, pattern) or fnmatch.fnmatch(os.path.basename(relative), pattern):
            return True
    return False


def reason(exc: OSError) -> str:
    """A plain reason, because 'Errno 13' tells the person nothing."""
    import errno

    table = {
        errno.EACCES: "permission denied",
        errno.EPERM: "not allowed",
        errno.ENOENT: "gone since it was listed",
        errno.EISDIR: "a folder where a file was expected",
        errno.ENOTDIR: "not a folder",
        errno.ELOOP: "a link that points at itself",
        errno.ENAMETOOLONG: "name too long",
        errno.EMFILE: "too many files open at once",
    }
    if exc.errno in table:
        return table[exc.errno]
    return str(exc) or exc.__class__.__name__


def timestamp() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
