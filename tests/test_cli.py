"""The command line: what it prints, and what it tells a script through the exit code."""

import contextlib
import io
import json
import os
import tempfile
import unittest

from backupcheck import cli
from backupcheck.compare import compare
from backupcheck.manifest import Entry, Manifest
from backupcheck.report import render


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CommandCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="backupcheck-cli-")
        self.addCleanup(self._cleanup)
        self.original = os.path.join(self.root, "original")
        self.copy = os.path.join(self.root, "copy")
        self.manifest_path = os.path.join(self.root, "before.manifest.json")
        os.makedirs(self.original)
        os.makedirs(self.copy)

    def _cleanup(self):
        import shutil

        for base, folders, files in os.walk(self.root):
            for name in folders:
                try:
                    os.chmod(os.path.join(base, name), 0o755)
                except OSError:
                    pass
        shutil.rmtree(self.root, ignore_errors=True)

    def write(self, folder, relative, text):
        path = os.path.join(folder, relative)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def snapshot(self, folder=None, *extra):
        code, out, err = run("snapshot", folder or self.original, "--out", self.manifest_path, *extra)
        self.assertEqual(code, 0, err)
        return out


class SnapshotTests(CommandCase):
    def test_a_snapshot_says_what_it_wrote(self):
        self.write(self.original, "a.txt", "hello")
        out = self.snapshot()
        self.assertIn("Fingerprinted 1 files", out)
        self.assertTrue(os.path.exists(self.manifest_path))

    def test_a_folder_that_is_not_there_is_refused_with_a_reason(self):
        code, out, err = run("snapshot", os.path.join(self.root, "nowhere"), "--out", self.manifest_path)
        self.assertEqual(code, 2)
        self.assertIn("not a folder", err)


class CheckTests(CommandCase):
    def test_a_faithful_copy_is_clean_and_exits_zero(self):
        self.write(self.original, "a.txt", "hello")
        self.write(self.original, "sub/b.txt", "there")
        self.snapshot()
        for relative in ("a.txt", "sub/b.txt"):
            with open(os.path.join(self.original, relative), encoding="utf-8") as handle:
                self.write(self.copy, relative, handle.read())
        code, out, err = run("check", self.copy, "--against", self.manifest_path)
        self.assertEqual(code, 0, out + err)
        self.assertIn("Nothing is missing and nothing changed.", out)
        self.assertIn("holds 2 of the 2 files", out)

    def test_a_changed_file_is_named_and_exits_one(self):
        self.write(self.original, "a.txt", "hello")
        self.snapshot()
        self.write(self.copy, "a.txt", "hello there")
        code, out, err = run("check", self.copy, "--against", self.manifest_path)
        self.assertEqual(code, 1)
        self.assertIn("Changed content:", out)
        self.assertIn("a.txt", out)
        self.assertIn("5 B → 11 B", out)

    def test_a_file_that_did_not_arrive_is_named(self):
        self.write(self.original, "a.txt", "hello")
        self.snapshot()
        code, out, err = run("check", self.copy, "--against", self.manifest_path)
        self.assertEqual(code, 1)
        self.assertIn("Missing, and was in the earlier fingerprint:", out)

    def test_a_rename_is_reported_as_a_move(self):
        self.write(self.original, "a.txt", "hello")
        self.snapshot()
        self.write(self.copy, "renamed.txt", "hello")
        code, out, err = run("check", self.copy, "--against", self.manifest_path)
        self.assertEqual(code, 1)
        self.assertIn("Moved: the same bytes, at a different path:", out)
        self.assertIn("a.txt → renamed.txt", out)

    def test_json_output_carries_the_lists_and_the_verdict(self):
        self.write(self.original, "a.txt", "hello")
        self.snapshot()
        self.write(self.copy, "a.txt", "hello there")
        self.write(self.copy, "b.txt", "new")
        code, out, err = run("check", self.copy, "--against", self.manifest_path, "--json")
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertFalse(payload["clean"])
        self.assertEqual(payload["changed"], ["a.txt"])
        self.assertEqual(payload["added"], ["b.txt"])
        self.assertEqual(payload["same"], 0, "the one file in the original changed, so nothing matched")

    def test_a_manifest_that_is_not_there_exits_two(self):
        self.write(self.copy, "a.txt", "hello")
        code, out, err = run("check", self.copy, "--against", os.path.join(self.root, "nothing.json"))
        self.assertEqual(code, 2)
        self.assertIn("no manifest", err)

    def test_by_default_files_with_the_same_size_and_time_are_not_read_again(self):
        self.write(self.original, "a.txt", "hello")
        self.snapshot()
        self.write(self.copy, "a.txt", "hello")
        stat = os.stat(os.path.join(self.original, "a.txt"))
        os.utime(os.path.join(self.copy, "a.txt"), ns=(stat.st_atime_ns, stat.st_mtime_ns))
        code, out, err = run("check", self.copy, "--against", self.manifest_path)
        self.assertEqual(code, 0, out + err)
        self.assertIn("Not read this time", out)
        self.assertIn("--deep", out)

    def test_the_report_does_not_call_an_unread_file_proved(self):
        self.write(self.original, "a.txt", "hello")
        self.snapshot()
        self.write(self.copy, "a.txt", "hello")
        stat = os.stat(os.path.join(self.original, "a.txt"))
        os.utime(os.path.join(self.copy, "a.txt"), ns=(stat.st_atime_ns, stat.st_mtime_ns))
        code, out, err = run("check", self.copy, "--against", self.manifest_path, "--json")
        self.assertEqual(code, 0, out + err)
        holds = json.loads(out)["holds"]
        self.assertEqual(holds["matched"], 1)
        self.assertEqual(holds["verified"], 0, "the file was not read this run")
        code, out, err = run("check", self.copy, "--against", self.manifest_path)
        self.assertIn("taken on size and modification time alone", out)

    def test_deep_reads_every_byte_and_says_nothing_about_skipping(self):
        self.write(self.original, "a.txt", "hello")
        self.snapshot()
        self.write(self.copy, "a.txt", "hello")
        code, out, err = run("check", self.copy, "--against", self.manifest_path, "--deep")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("Not read this time", out)
        self.assertIn("byte for byte", out)

    def test_an_excluded_name_is_ignored_on_both_sides(self):
        self.write(self.original, "a.txt", "hello")
        self.write(self.original, "thumbs.db", "junk")
        self.snapshot(self.original, "--exclude", "thumbs.db")
        self.write(self.copy, "a.txt", "hello")
        self.write(self.copy, "thumbs.db", "junk")
        code, out, err = run("check", self.copy, "--against", self.manifest_path, "--exclude", "thumbs.db")
        self.assertEqual(code, 0, out + err)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can read anything")
    def test_a_file_that_cannot_be_read_makes_the_exit_code_two(self):
        self.write(self.original, "a.txt", "hello")
        self.snapshot()
        path = self.write(self.copy, "a.txt", "hello")
        os.chmod(path, 0o000)
        code, out, err = run("check", self.copy, "--against", self.manifest_path)
        self.assertEqual(code, 2)
        self.assertIn("Could not be read:", out)
        self.assertIn("permission denied", out)


class DuplicateTests(CommandCase):
    def test_files_with_the_same_bytes_are_grouped(self):
        self.write(self.original, "one.txt", "same")
        self.write(self.original, "two.txt", "same")
        self.write(self.original, "other.txt", "different")
        self.snapshot()
        code, out, err = run("duplicates", self.manifest_path)
        self.assertEqual(code, 0, err)
        self.assertIn("1 lots of files hold the same bytes", out)
        self.assertIn("one.txt", out)
        self.assertIn("two.txt", out)

    def test_the_json_form_counts_the_wasted_bytes(self):
        self.write(self.original, "one.txt", "same")
        self.write(self.original, "two.txt", "same")
        self.snapshot()
        code, out, err = run("duplicates", self.manifest_path, "--json")
        payload = json.loads(out)
        self.assertEqual(len(payload["groups"]), 1)
        self.assertEqual(payload["wasted_bytes"], 4)

    def test_a_folder_with_no_repeats_says_so(self):
        self.write(self.original, "one.txt", "same")
        self.snapshot()
        code, out, err = run("duplicates", self.manifest_path)
        self.assertEqual(code, 0)
        self.assertIn("No two files hold the same bytes.", out)


class ReportTests(unittest.TestCase):
    def test_a_long_list_is_trimmed_and_says_how_many_were_left_out(self):
        entries = [Entry(f"f{index:02d}.txt", "file", size=1, mtime_ns=1, digest="a" * 64) for index in range(50)]
        before = Manifest(root="/r", entries=[], created_at="now")
        after = Manifest(root="/r", entries=entries, created_at="now")
        text = render(compare(before, after), before, after)
        self.assertIn("… and 10 more", text)
        self.assertIn("The earlier fingerprint listed no files at all.", text)

    def test_sizes_are_written_the_way_a_person_reads_them(self):
        from backupcheck.report import human_size

        self.assertEqual(human_size(0), "0 B")
        self.assertEqual(human_size(999), "999 B")
        self.assertEqual(human_size(2048), "2.0 KB")
        self.assertEqual(human_size(None), "?")


if __name__ == "__main__":
    unittest.main()
