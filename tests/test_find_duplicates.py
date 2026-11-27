import os
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "scripts",
    "find_duplicates.py",
)
sys.path.insert(0, os.path.dirname(SCRIPT))

import find_duplicates  # noqa: E402


def write(path, content, mtime=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(content)
    if mtime is not None:
        os.utime(path, (mtime, mtime))


class FindDuplicatesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def p(self, *parts):
        return os.path.join(self.dir, *parts)

    def run_script(self, *args):
        return subprocess.run(
            [sys.executable, SCRIPT, self.dir, *args],
            capture_output=True,
            text=True,
        )

    def test_finds_identical_files(self):
        write(self.p("a.txt"), b"hello")
        write(self.p("b.txt"), b"hello")
        write(self.p("c.txt"), b"other")
        groups = find_duplicates.find_duplicates(self.dir)
        self.assertEqual(len(groups), 1)
        self.assertEqual(sorted(groups[0]), [self.p("a.txt"), self.p("b.txt")])

    def test_same_size_different_content_not_duplicates(self):
        write(self.p("a.txt"), b"hello")
        write(self.p("b.txt"), b"hellx")
        self.assertEqual(find_duplicates.find_duplicates(self.dir), [])

    def test_no_files(self):
        self.assertEqual(find_duplicates.find_duplicates(self.dir), [])

    def test_empty_files_are_duplicates(self):
        write(self.p("a"), b"")
        write(self.p("b"), b"")
        self.assertEqual(len(find_duplicates.find_duplicates(self.dir)), 1)

    def test_subfolders_only_with_recursive(self):
        write(self.p("a.txt"), b"hello")
        write(self.p("sub", "b.txt"), b"hello")
        self.assertEqual(find_duplicates.find_duplicates(self.dir), [])
        groups = find_duplicates.find_duplicates(self.dir, recursive=True)
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]), 2)

    def test_oldest_file_is_kept_first(self):
        now = time.time()
        write(self.p("new.txt"), b"same", mtime=now)
        write(self.p("old.txt"), b"same", mtime=now - 1000)
        groups = find_duplicates.find_duplicates(self.dir)
        self.assertEqual(groups[0][0], self.p("old.txt"))

    def test_symlinks_ignored(self):
        write(self.p("a.txt"), b"hello")
        os.symlink(self.p("a.txt"), self.p("link.txt"))
        self.assertEqual(find_duplicates.find_duplicates(self.dir), [])

    def test_dry_run_deletes_nothing(self):
        write(self.p("a.txt"), b"hello")
        write(self.p("b.txt"), b"hello")
        result = self.run_script()
        self.assertEqual(result.returncode, 0)
        self.assertIn("Dry run", result.stdout)
        self.assertTrue(os.path.exists(self.p("a.txt")))
        self.assertTrue(os.path.exists(self.p("b.txt")))

    def test_delete_keeps_oldest_and_removes_rest(self):
        now = time.time()
        write(self.p("old.txt"), b"hello", mtime=now - 100)
        write(self.p("new.txt"), b"hello", mtime=now)
        write(self.p("sub", "copy.txt"), b"hello", mtime=now)
        write(self.p("unique.txt"), b"unique")
        result = self.run_script("-r", "--delete", "-y")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(os.path.exists(self.p("old.txt")))
        self.assertTrue(os.path.exists(self.p("unique.txt")))
        self.assertFalse(os.path.exists(self.p("new.txt")))
        self.assertFalse(os.path.exists(self.p("sub", "copy.txt")))

    def test_delete_aborts_without_confirmation(self):
        write(self.p("a.txt"), b"hello")
        write(self.p("b.txt"), b"hello")
        result = subprocess.run(
            [sys.executable, SCRIPT, self.dir, "--delete"],
            input="n\n",
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("Aborted", result.stdout)
        self.assertTrue(os.path.exists(self.p("a.txt")))
        self.assertTrue(os.path.exists(self.p("b.txt")))

    def test_no_duplicates_message(self):
        write(self.p("a.txt"), b"one")
        result = self.run_script()
        self.assertIn("No duplicate files found", result.stdout)

    def test_invalid_folder(self):
        result = subprocess.run(
            [sys.executable, SCRIPT, self.p("missing")],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not a directory", result.stderr)


if __name__ == "__main__":
    unittest.main()
