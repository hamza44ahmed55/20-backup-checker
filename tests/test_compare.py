"""Naming differences: what arrived, what went missing, what changed, what only moved."""

import unittest

from backupcheck.compare import compare
from backupcheck.manifest import Entry, Manifest

A = "a" * 64
B = "b" * 64
C = "c" * 64
EMPTY = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def manifest(*entries, root="/r"):
    return Manifest(root=root, entries=sorted(entries, key=lambda entry: entry.path), created_at="now")


def file(path, digest=A, size=1, mtime=1, **kwargs):
    return Entry(path, "file", size=size, mtime_ns=mtime, digest=digest, **kwargs)


class CompareTests(unittest.TestCase):
    def test_two_identical_fingerprints_are_clean(self):
        diff = compare(manifest(file("a.txt")), manifest(file("a.txt")))
        self.assertTrue(diff.is_clean())
        self.assertEqual(diff.same, 1)
        self.assertEqual(diff.counts()["added"], 0)

    def test_a_new_file_is_added(self):
        diff = compare(manifest(file("a.txt")), manifest(file("a.txt"), file("b.txt", digest=B)))
        self.assertEqual(diff.added, ["b.txt"])
        self.assertFalse(diff.is_clean())

    def test_a_file_that_did_not_arrive_is_missing(self):
        diff = compare(manifest(file("a.txt"), file("b.txt", digest=B)), manifest(file("a.txt")))
        self.assertEqual(diff.removed, ["b.txt"])

    def test_different_bytes_are_a_change(self):
        diff = compare(manifest(file("a.txt", digest=A)), manifest(file("a.txt", digest=B)))
        self.assertEqual(diff.changed, ["a.txt"])
        self.assertEqual(diff.moved, [])

    def test_the_same_bytes_with_a_new_timestamp_are_not_a_change(self):
        diff = compare(manifest(file("a.txt", mtime=1)), manifest(file("a.txt", mtime=2)))
        self.assertEqual(diff.changed, [])
        self.assertEqual(diff.touched, ["a.txt"])
        self.assertTrue(diff.is_clean(), "a new timestamp is not a lost file")

    def test_a_file_that_became_a_folder_is_a_change(self):
        after = manifest(Entry("a.txt", "dir", mtime_ns=2))
        diff = compare(manifest(file("a.txt")), after)
        self.assertEqual(diff.changed, ["a.txt"])

    def test_a_link_that_points_somewhere_else_is_a_change(self):
        before = manifest(Entry("link", "symlink", target="one"))
        after = manifest(Entry("link", "symlink", target="two"))
        self.assertEqual(compare(before, after).changed, ["link"])

    def test_a_link_that_still_points_at_the_same_place_is_unchanged(self):
        before = manifest(Entry("link", "symlink", target="one"))
        self.assertEqual(compare(before, before).same, 1)

    def test_a_rename_is_reported_as_a_move_not_a_loss(self):
        before = manifest(file("old.txt", digest=A))
        after = manifest(file("new.txt", digest=A))
        diff = compare(before, after)
        self.assertEqual(diff.moved, [("old.txt", "new.txt")])
        self.assertEqual(diff.removed, [])
        self.assertEqual(diff.added, [])
        self.assertFalse(diff.is_clean(), "the paths differ, so the copy is not the same tree")
        self.assertEqual(diff.counts()["removed"], 0)
        self.assertEqual(diff.counts()["added"], 0)

    def test_two_identical_files_gone_and_one_arrived_is_not_called_a_move(self):
        before = manifest(file("one.txt", digest=A), file("two.txt", digest=A))
        after = manifest(file("three.txt", digest=A))
        diff = compare(before, after)
        self.assertEqual(diff.moved, [])
        self.assertEqual(diff.removed, ["one.txt", "two.txt"])
        self.assertEqual(diff.added, ["three.txt"])

    def test_empty_files_are_only_called_a_move_when_the_pairing_is_certain(self):
        before = manifest(file("one.txt", digest=EMPTY, size=0), file("two.txt", digest=EMPTY, size=0))
        after = manifest(file("three.txt", digest=EMPTY, size=0))
        self.assertEqual(compare(before, after).moved, [])

    def test_one_empty_file_for_one_empty_file_is_a_move(self):
        before = manifest(file("one.txt", digest=EMPTY, size=0))
        after = manifest(file("three.txt", digest=EMPTY, size=0))
        self.assertEqual(compare(before, after).moved, [("one.txt", "three.txt")])

    def test_a_file_that_could_not_be_read_is_named_with_its_reason(self):
        after = manifest(Entry("locked.txt", "error", error="permission denied"))
        diff = compare(manifest(file("locked.txt")), after)
        self.assertEqual(diff.unreadable, [("locked.txt", "permission denied")])
        self.assertFalse(diff.is_clean())

    def test_a_file_that_was_not_read_again_is_flagged_not_silently_trusted(self):
        after = manifest(file("a.txt", unverified=True))
        diff = compare(manifest(file("a.txt")), after)
        self.assertEqual(diff.unverified, ["a.txt"])
        self.assertEqual(diff.changed, [])

    def test_a_file_that_changed_while_being_read_is_flagged(self):
        after = manifest(file("a.txt", unstable=True))
        diff = compare(manifest(file("a.txt")), after)
        self.assertEqual(diff.unstable, ["a.txt"])

    def test_a_file_that_changed_while_being_read_blocks_a_clean_result(self):
        after = manifest(file("a.txt", unstable=True))
        diff = compare(manifest(file("a.txt")), after)
        self.assertFalse(diff.is_clean(), "the check does not know what its bytes are")
        self.assertEqual(diff.same, 0)

    def test_an_unreadable_path_that_is_new_is_not_called_added(self):
        after = manifest(Entry("locked.txt", "error", error="permission denied"))
        diff = compare(manifest(), after)
        self.assertEqual(diff.added, [])
        self.assertEqual(diff.unreadable, [("locked.txt", "permission denied")])

    def test_a_file_under_a_folder_that_would_not_open_is_unknown_not_missing(self):
        after = manifest(Entry("closed", "error", error="permission denied"))
        diff = compare(manifest(file("closed/a.txt")), after)
        self.assertEqual(diff.removed, [])
        self.assertEqual(
            sorted(diff.unreadable),
            [("closed", "permission denied"), ("closed/a.txt", "inside a folder that could not be opened")],
        )

    def test_a_file_with_no_digest_and_a_new_size_is_a_change(self):
        after = manifest(Entry("a.txt", "file", size=9, mtime_ns=1))
        diff = compare(manifest(file("a.txt", size=4)), after)
        self.assertEqual(diff.changed, ["a.txt"])

    def test_a_special_file_is_compared_by_kind(self):
        before = manifest(Entry("pipe", "special"))
        self.assertEqual(compare(before, manifest(Entry("pipe", "special"))).same, 1)
        self.assertEqual(compare(before, manifest(file("pipe"))).changed, ["pipe"])

    def test_folders_count_as_unchanged_and_are_compared_for_added_and_missing(self):
        before = manifest(Entry("sub", "dir"), file("sub/a.txt"))
        after = manifest(Entry("sub", "dir"), file("sub/a.txt"), Entry("other", "dir"))
        diff = compare(before, after)
        self.assertEqual(diff.added, ["other"])
        self.assertEqual(diff.same, 2)

    def test_counts_add_up(self):
        before = manifest(file("keep.txt"), file("gone.txt", digest=B), file("edit.txt", digest=C))
        after = manifest(file("keep.txt"), file("edit.txt", digest=A), file("new.txt", digest=B))
        counts = compare(before, after).counts()
        self.assertEqual(counts["same"], 1)
        self.assertEqual(counts["changed"], 1)
        self.assertEqual(counts["moved"], 1)
        self.assertEqual(counts["added"], 0)
        self.assertEqual(counts["removed"], 0)


if __name__ == "__main__":
    unittest.main()
