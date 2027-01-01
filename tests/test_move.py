import argparse
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from unittest import mock

from mixarchive import cli


class Move(unittest.TestCase):
    """`mixarchive move` copies a collection, checks the copy, re-registers it, and removes the
    old copy only with --delete-old, once every file matches its copy byte for byte."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = os.path.join(self.tmp.name, "old", "jungle")
        for rel, data in (("_mixarchive/config.json", b"{}"), ("mix.opus", b"audio" * 100),
                          ("split/mp3/Mix/01 One.mp3", b"mp3" * 50)):
            path = os.path.join(self.src, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(data)
        self.registered = []
        for patch in (mock.patch.object(cli, "library", return_value={"jungle": self.src}),
                      mock.patch.object(cli, "register", side_effect=lambda n, p: self.registered.append((n, p)))):
            patch.start()
            self.addCleanup(patch.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def move(self, dest, delete_old=True):
        with contextlib.redirect_stdout(io.StringIO()):
            cli.cmd_move(argparse.Namespace(collection="jungle", dest=dest, delete_old=delete_old))

    def files(self, root):
        return sorted(os.path.relpath(os.path.join(d, f), root) for d, _, fs in os.walk(root) for f in fs)

    def test_it_moves_the_collection_and_removes_the_old_copy(self):
        dest = os.path.join(self.tmp.name, "new", "jungle")
        before = self.files(self.src)
        self.move(dest)
        self.assertEqual(self.files(dest), before)
        self.assertFalse(os.path.exists(self.src))
        self.assertEqual(self.registered, [("jungle", dest)])

    def test_it_refuses_a_folder_inside_the_collection(self):
        before = self.files(self.src)
        with self.assertRaises(SystemExit):
            self.move(os.path.join(self.src, "moved"))
        self.assertEqual(self.files(self.src), before)
        self.assertEqual(self.registered, [])

    def test_it_refuses_a_folder_the_collection_is_in(self):
        with self.assertRaises(SystemExit):
            self.move(os.path.dirname(self.src))
        self.assertEqual(self.registered, [])

    def test_a_copy_that_differs_keeps_the_old_copy_and_its_registration(self):
        dest = os.path.join(self.tmp.name, "new", "jungle")
        os.makedirs(dest)
        with open(os.path.join(dest, "mix.opus"), "wb") as fh:      # same size, other bytes: left from before
            fh.write(b"AUDIO" * 100)
        with self.assertRaises(SystemExit):
            self.move(dest)
        self.assertTrue(os.path.isfile(os.path.join(self.src, "mix.opus")))
        self.assertEqual(self.registered, [])

    def test_files_that_appear_while_copying_keep_the_old_copy_and_its_registration(self):
        real_copy = shutil.copy2
        for delete_old in (True, False):
            with self.subTest(delete_old=delete_old):
                dest = os.path.join(self.tmp.name, f"new-{delete_old}", "jungle")
                late = os.path.join(self.src, f"late-{delete_old}.opus")

                def copy_and_add(a, b):
                    with open(late, "wb") as fh:        # e.g. a download still running
                        fh.write(b"late")
                    return real_copy(a, b)
                with mock.patch.object(cli.shutil, "copy2", side_effect=copy_and_add):
                    with self.assertRaises(SystemExit):
                        self.move(dest, delete_old=delete_old)
                self.assertTrue(os.path.isfile(late))
                self.assertEqual(self.registered, [])     # the copy hasn't got it: still the old one

    def test_without_delete_old_both_copies_stay(self):
        dest = os.path.join(self.tmp.name, "new", "jungle")
        self.move(dest, delete_old=False)
        self.assertEqual(self.files(dest), self.files(self.src))


if __name__ == "__main__":
    unittest.main()
