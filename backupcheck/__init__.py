"""Check whether a copy of a folder really holds the same files as the original."""

from .compare import Diff, compare
from .manifest import Entry, Manifest, ManifestError, hash_file, load, save, scan

__all__ = ["Diff", "compare", "Entry", "Manifest", "ManifestError", "hash_file", "load", "save", "scan"]
