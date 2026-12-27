"""What a fingerprint has to get right: every path, the right bytes, and no pretending."""

import json
import os
import tempfile
import unittest

from backupcheck import manifest as manifests
from backupcheck.manifest import Entry, Manifest, ManifestError

EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


class FolderCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="backupcheck-test-")
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        for base, folders, files in os.walk(self.root):
            for name in folders:
                os.chmod(os.path.join(base, name), 0o755)
        for base, folders, files in os.walk(self.root):
            for name in files:
                try:
                    os.chmod(os.path.join(base, name), 0o644)
                except OSError:
                    pass
        import shutil

        shutil.rmtree(self.root, ignore_errors=True)

    def write(self, relative, text):
        path = os.path.join(self.root, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True) if os.path.dirname(path) else None
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path


class HashTests(FolderCase):
    def test_empty_file_has_the_known_empty_digest(self):
        path = self.write("empty.txt", "")
        self.assertEqual(manifests.hash_file(path), EMPTY_SHA256)

    def test_chunked_read_matches_a_whole_read(self):
        path = self.write("big.txt", "abcdef" * 5000)
        self.assertEqual(manifests.hash_file(path, chunk=7), manifests.hash_file(path, chunk=1 << 20))

    def test_one_changed_byte_changes_the_digest(self):
        one = self.write("one.txt", "backup")
        two = self.write("two.txt", "Backup")
        self.assertNotEqual(manifests.hash_file(one), manifests.hash_file(two))

    def test_a_missing_file_raises_rather_than_returning_an_empty_digest(self):
        with self.assertRaises(OSError):
            manifests.hash_file(os.path.join(self.root, "nothing-here"))


class ScanTests(FolderCase):
    def test_files_folders_and_sizes_are_recorded(self):
        self.write("a.txt", "hello")
        self.write("sub/b.txt", "")
        found = manifests.scan(self.root)
        paths = [entry.path for entry in found.entries]
        self.assertEqual(paths, ["a.txt", "sub", "sub/b.txt"])
        kinds = {entry.path: entry.kind for entry in found.entries}
        self.assertEqual(kinds["sub"], "dir")
        sizes = {entry.path: entry.size for entry in found.entries if entry.kind == "file"}
        self.assertEqual(sizes, {"a.txt": 5, "sub/b.txt": 0})

    def test_entries_are_sorted_by_path(self):
        for name in ("z.txt", "a.txt", "m/x.txt", "b/y.txt"):
            self.write(name, "x")
        found = manifests.scan(self.root)
        self.assertEqual([entry.path for entry in found.entries], sorted(entry.path for entry in found.entries))

    def test_a_named_pipe_is_recorded_and_never_opened(self):
        path = os.path.join(self.root, "pipe")
        os.mkfifo(path)
        found = manifests.scan(self.root)
        entry = found.index()["pipe"]
        self.assertEqual(entry.kind, "special")
        self.assertIsNone(entry.digest)

    def test_a_future_manifest_format_is_refused(self):
        with self.assertRaises(ManifestError):
            Manifest.from_dict({"format": "backupcheck/9", "entries": []})

    def test_a_folder_where_a_manifest_was_expected_is_refused(self):
        with self.assertRaises(ManifestError):
            manifests.load(self.root)

    def test_a_digest_from_an_unstable_file_is_not_reused_in_fast_mode(self):
        self.write("a.txt", "hello")
        first = manifests.scan(self.root)
        first.index()["a.txt"].unstable = True
        again = manifests.scan(self.root, deep=False, previous=first)
        self.assertFalse(again.index()["a.txt"].unverified, "an unstable digest is not worth keeping")

    def test_a_folder_that_is_not_there_is_refused(self):
        with self.assertRaises(ManifestError):
            manifests.scan(os.path.join(self.root, "missing"))

    def test_a_file_instead_of_a_folder_is_refused(self):
        path = self.write("file.txt", "x")
        with self.assertRaises(ManifestError):
            manifests.scan(path)

    def test_symlinks_are_recorded_and_not_followed(self):
        self.write("real/a.txt", "x")
        os.symlink("real", os.path.join(self.root, "link"))
        found = manifests.scan(self.root)
        kinds = {entry.path: entry for entry in found.entries}
        self.assertEqual(kinds["link"].kind, "symlink")
        self.assertEqual(kinds["link"].target, "real")
        self.assertNotIn("link/a.txt", kinds)

    def test_a_broken_symlink_is_still_recorded(self):
        os.symlink("nowhere", os.path.join(self.root, "dangling"))
        found = manifests.scan(self.root)
        self.assertEqual(found.entries[0].kind, "symlink")
        self.assertEqual(found.entries[0].target, "nowhere")

    def test_following_symlinks_does_not_loop_forever(self):
        self.write("real/a.txt", "x")
        os.symlink("..", os.path.join(self.root, "real", "up"))
        found = manifests.scan(self.root, follow_symlinks=True)
        paths = [entry.path for entry in found.entries]
        self.assertLess(len(paths), 20)
        self.assertIn("real/a.txt", paths)

    def test_exclude_skips_a_whole_subtree(self):
        self.write("keep.txt", "x")
        self.write("cache/big.bin", "x")
        self.write("cache/deep/also.bin", "x")
        found = manifests.scan(self.root, exclude=("cache",))
        self.assertEqual([entry.path for entry in found.entries], ["keep.txt"])

    def test_exclude_matches_a_pattern(self):
        self.write("a.tmp", "x")
        self.write("a.txt", "x")
        found = manifests.scan(self.root, exclude=("*.tmp",))
        self.assertEqual([entry.path for entry in found.entries], ["a.txt"])


class FastPathTests(FolderCase):
    def test_fast_mode_keeps_the_old_digest_and_says_it_did_not_read(self):
        self.write("a.txt", "hello")
        first = manifests.scan(self.root)
        again = manifests.scan(self.root, deep=False, previous=first)
        entry = again.index()["a.txt"]
        self.assertTrue(entry.unverified)
        self.assertEqual(entry.digest, first.index()["a.txt"].digest)

    def test_a_new_size_forces_a_real_read(self):
        path = self.write("a.txt", "hello")
        first = manifests.scan(self.root)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("hello there")
        again = manifests.scan(self.root, deep=False, previous=first)
        entry = again.index()["a.txt"]
        self.assertFalse(entry.unverified)
        self.assertNotEqual(entry.digest, first.index()["a.txt"].digest)

    def test_a_new_timestamp_with_the_same_bytes_is_read_again_in_fast_mode(self):
        path = self.write("a.txt", "hello")
        first = manifests.scan(self.root)
        os.utime(path, ns=(1, 1))
        again = manifests.scan(self.root, deep=False, previous=first)
        self.assertFalse(again.index()["a.txt"].unverified)

    def test_a_file_written_while_it_is_read_is_called_unstable(self):
        path = self.write("a.txt", "hello")
        original = manifests.hash_file

        def meddling(target, chunk=manifests.CHUNK):
            with open(target, "a", encoding="utf-8") as handle:
                handle.write("more")
            return original(target, chunk)

        manifests.hash_file = meddling
        try:
            digest, size, mtime_ns, stable = manifests.digest_settled(path)
            entry = manifests.scan(self.root).index()["a.txt"]
        finally:
            manifests.hash_file = original
        self.assertFalse(stable, "a file that grew during both reads is not stable")
        self.assertEqual(size, 13)
        self.assertTrue(entry.unstable)
        self.assertGreaterEqual(entry.size, 13)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can read anything")
    def test_a_file_that_cannot_be_read_is_reported_not_skipped(self):
        path = self.write("secret.txt", "x")
        os.chmod(path, 0o000)
        found = manifests.scan(self.root)
        entry = found.index()["secret.txt"]
        self.assertEqual(entry.kind, "error")
        self.assertEqual(entry.error, "permission denied")

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can enter anything")
    def test_a_folder_that_cannot_be_listed_is_reported_not_skipped(self):
        self.write("closed/a.txt", "x")
        os.chmod(os.path.join(self.root, "closed"), 0o000)
        found = manifests.scan(self.root)
        kinds = {entry.path: entry.kind for entry in found.entries}
        self.assertEqual(kinds["closed"], "error")
        self.assertNotIn("closed/a.txt", kinds)
        paths = [entry.path for entry in found.entries]
        self.assertEqual(len(paths), len(set(paths)), "a path must not appear twice")


class ManifestFileTests(FolderCase):
    def test_round_trip_keeps_every_field(self):
        self.write("a.txt", "hello")
        os.symlink("a.txt", os.path.join(self.root, "link"))
        first = manifests.scan(self.root)
        path = os.path.join(self.root, "m.json")
        manifests.save(first, path)
        back = manifests.load(path)
        self.assertEqual([entry.to_dict() for entry in first.entries], [entry.to_dict() for entry in back.entries])
        self.assertEqual(back.root, first.root)
        self.assertEqual(back.created_at, first.created_at)

    def test_saving_leaves_no_temporary_file_behind(self):
        first = Manifest(root=self.root, entries=[], created_at="now")
        path = os.path.join(self.root, "m.json")
        manifests.save(first, path)
        leftovers = [name for name in os.listdir(self.root) if name.startswith(".manifest-")]
        self.assertEqual(leftovers, [])

    def test_a_manifest_that_is_not_json_is_refused(self):
        path = os.path.join(self.root, "bad.json")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("{not json")
        with self.assertRaises(ManifestError):
            manifests.load(path)

    def test_a_missing_manifest_is_refused_with_a_plain_reason(self):
        with self.assertRaises(ManifestError):
            manifests.load(os.path.join(self.root, "nothing.json"))

    def test_a_manifest_from_another_tool_is_refused(self):
        with self.assertRaises(ManifestError):
            Manifest.from_dict({"format": "something-else/1", "entries": []})

    def test_an_unsupported_hash_is_refused(self):
        with self.assertRaises(ManifestError):
            Manifest.from_dict({"format": "backupcheck/1", "algorithm": "md5", "entries": []})

    def test_the_same_path_twice_is_refused(self):
        with self.assertRaises(ManifestError):
            Manifest.from_dict(
                {
                    "format": "backupcheck/1",
                    "entries": [{"path": "a", "kind": "file"}, {"path": "a", "kind": "file"}],
                }
            )

    def test_a_path_that_climbs_out_of_the_folder_is_refused(self):
        with self.assertRaises(ManifestError):
            Entry.from_dict({"path": "../etc/passwd", "kind": "file"})

    def test_an_absolute_path_is_refused(self):
        with self.assertRaises(ManifestError):
            Entry.from_dict({"path": "/etc/passwd", "kind": "file"})

    def test_a_digest_that_is_not_hexadecimal_is_refused(self):
        with self.assertRaises(ManifestError):
            Entry.from_dict({"path": "a", "kind": "file", "digest": "z" * 64})

    def test_an_unknown_kind_is_refused(self):
        with self.assertRaises(ManifestError):
            Entry.from_dict({"path": "a", "kind": "socket"})

    def test_a_negative_size_is_refused(self):
        with self.assertRaises(ManifestError):
            Entry.from_dict({"path": "a", "kind": "file", "size": -1})

    def test_entries_are_sorted_when_loaded(self):
        loaded = Manifest.from_dict(
            {
                "format": "backupcheck/1",
                "entries": [{"path": "z", "kind": "file"}, {"path": "a", "kind": "file"}],
            }
        )
        self.assertEqual([entry.path for entry in loaded.entries], ["a", "z"])

    def test_the_written_file_is_json_a_person_can_read(self):
        first = Manifest(root="/x", entries=[Entry("a.txt", "file", size=1, digest=EMPTY_SHA256)], created_at="now")
        path = os.path.join(self.root, "m.json")
        manifests.save(first, path)
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        self.assertEqual(data["format"], manifests.FORMAT)
        self.assertEqual(data["entries"][0]["path"], "a.txt")


if __name__ == "__main__":
    unittest.main()
