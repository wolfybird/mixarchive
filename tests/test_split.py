import argparse
import contextlib
import io
import json
import os
import tempfile
import time
import unittest
from unittest import mock

from mixarchive import cli
from mixarchive.split import track_name


def fake_split_mix(calls, fail=(), stop=()):
    """Stands in for split_mix (ffmpeg): writes each track file and the full mix, returns rows.
    A mix in fail fails before it writes anything; one in stop is stopped once its files are
    on disk (the last of them half written, as far as any run can tell)."""
    def split_mix(mix, tracks, src, out_root, fmt, art_dir=None, mains=False, dry_run=False, log=print, norm=None):
        calls.append(mix["video_id"])
        if mix["video_id"] in fail:
            raise RuntimeError("ffmpeg failed")
        base = os.path.join(out_root, "MP3 320")
        rows = []
        for t in tracks:
            dst = os.path.join(base, cli.mix_folder(mix["album"]), track_name(t, ".mp3"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as fh:
                fh.write(b"mp3")
            rows.append({"mix": mix["album"], "video_id": mix["video_id"], "track": t["n"],
                         "artist": t["artist"], "title": t["title"], "file": os.path.relpath(dst, base)})
        if mains:
            dst = os.path.join(base, "_full mixes", cli.mix_folder(mix["album"]) + ".mp3")
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as fh:
                fh.write(b"mp3")
        if mix["video_id"] in stop:
            raise RuntimeError("stopped")
        return rows
    return split_mix


class Split(unittest.TestCase):
    """split cuts a mix again only when what its files are made from changed: never every mix on
    every update, and a mix's old files go only once it has split again."""

    MIXES = {"aaaaaaaaaaa": ("Mix One", ["00:00 A - One", "05:00 B - Two"]),
             "bbbbbbbbbbb": ("Mix Two", ["00:00 C - Three", "04:00 D - Four"]),
             "ccccccccccc": ("Live Set", ["# no times: the full mix only"])}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        state = os.path.join(self.root, "_mixarchive")
        os.makedirs(os.path.join(state, "tracklists"))
        with open(os.path.join(state, "collection.json"), "w") as fh:
            json.dump({"name": "test", "formats": ["mp3"], "mains": True}, fh)
        sources = []
        for vid, (album, lines) in self.MIXES.items():
            sources.append({"key": album, "video_id": vid, "kind": "mix", "original": f"{vid}.opus"})
            with open(os.path.join(self.root, f"{vid}.opus"), "wb") as fh:
                fh.write(b"opus" * 100)
            self.write_tracklist(vid, album, lines)
        with open(os.path.join(state, "sources.json"), "w") as fh:
            json.dump(sources, fh)
        self.calls = []

    def tearDown(self):
        self.tmp.cleanup()

    def write_tracklist(self, vid, album, lines):
        with open(os.path.join(self.root, "_mixarchive", "tracklists", f"{vid}.txt"), "w", encoding="utf-8") as fh:
            fh.write(f"@album: {album}\n" + "\n".join(lines) + "\n")

    def add_mix(self, vid, key, album, lines):
        path = os.path.join(self.root, "_mixarchive", "sources.json")
        with open(path) as fh:
            sources = json.load(fh)
        sources.append({"key": key, "video_id": vid, "kind": "mix", "original": f"{vid}.opus"})
        with open(path, "w") as fh:
            json.dump(sources, fh)
        with open(os.path.join(self.root, f"{vid}.opus"), "wb") as fh:
            fh.write(b"opus" * 100)
        self.write_tracklist(vid, album, lines)

    def split(self, force=False, fail=(), stop=()):
        a = argparse.Namespace(collection=self.root, only=None, force=force, kind=None, formats=None,
                               jobs=1, dry_run=False)
        self.calls.clear()
        with mock.patch.object(cli, "split_mix", fake_split_mix(self.calls, fail, stop)), \
                contextlib.redirect_stdout(io.StringIO()):
            cli.cmd_split(a)
        return sorted(self.calls)

    def track(self, album, name):
        return os.path.join(self.root, "split", "MP3 320", album, name)

    def test_a_second_run_splits_nothing(self):
        self.assertEqual(self.split(), sorted(self.MIXES))
        self.assertEqual(self.split(), [])

    def test_a_full_mix_without_tracks_is_not_redone(self):
        self.split()
        self.assertTrue(os.path.exists(os.path.join(self.root, "split", "MP3 320", "_full mixes", "Live Set.mp3")))
        os.remove(os.path.join(self.root, "_mixarchive", "splits.json"))      # also as an older mixarchive left it
        self.assertEqual(self.split(), [])

    def test_an_edited_tracklist_splits_that_mix_only_and_drops_its_old_names(self):
        self.split()
        self.write_tracklist("aaaaaaaaaaa", "Mix One", ["00:00 A - One", "05:00 B - Deux"])
        self.assertEqual(self.split(), ["aaaaaaaaaaa"])
        self.assertTrue(os.path.exists(self.track("Mix One", "02 - B - Deux.mp3")))
        self.assertFalse(os.path.exists(self.track("Mix One", "02 - B - Two.mp3")))
        self.assertTrue(os.path.exists(self.track("Mix Two", "02 - D - Four.mp3")))

    def test_a_missing_file_splits_that_mix_again(self):
        self.split()
        os.remove(self.track("Mix Two", "01 - C - Three.mp3"))
        self.assertEqual(self.split(), ["bbbbbbbbbbb"])

    def test_force_splits_every_mix(self):
        self.split()
        self.assertEqual(self.split(force=True), sorted(self.MIXES))

    def test_a_mix_split_before_this_record_is_kept_not_redone(self):
        self.split()
        os.remove(os.path.join(self.root, "_mixarchive", "splits.json"))      # as an older mixarchive left it
        self.assertEqual(self.split(), [])
        with open(os.path.join(self.root, "_mixarchive", "splits.json")) as fh:
            self.assertEqual(sorted(json.load(fh)["mp3"]), sorted(self.MIXES))

    def test_files_older_than_their_tracklist_are_redone_without_a_record(self):
        self.split()
        os.remove(os.path.join(self.root, "_mixarchive", "splits.json"))
        later = time.time() + 60          # the tracklist was edited after the split
        os.utime(os.path.join(self.root, "_mixarchive", "tracklists", "aaaaaaaaaaa.txt"), (later, later))
        self.assertEqual(self.split(), ["aaaaaaaaaaa"])

    def test_a_failed_split_keeps_that_mixs_old_files(self):
        self.split()
        for vid in ("aaaaaaaaaaa", "bbbbbbbbbbb"):
            album, lines = self.MIXES[vid]
            self.write_tracklist(vid, album, lines + ["09:00 E - Five"])
        with self.assertRaises(RuntimeError):
            self.split(fail=("aaaaaaaaaaa",))
        self.assertTrue(os.path.exists(self.track("Mix One", "01 - A - One.mp3")))     # not deleted up front
        self.assertTrue(os.path.exists(self.track("Mix One", "02 - B - Two.mp3")))
        self.assertEqual(self.split(), ["aaaaaaaaaaa", "bbbbbbbbbbb"])   # both still to do: nothing recorded

    def test_a_stopped_run_keeps_the_mixes_that_finished_with_their_rows(self):
        self.split()
        self.write_tracklist("aaaaaaaaaaa", "Mix One", ["00:00 A - One", "05:00 B - Deux"])
        self.write_tracklist("bbbbbbbbbbb", "Mix Two", ["00:00 C - Three", "04:00 D - Four", "08:00 E - Five"])
        with self.assertRaises(RuntimeError):
            self.split(fail=("bbbbbbbbbbb",))          # Mix One finishes first, then Mix Two fails
        with open(os.path.join(self.root, "split", "MP3 320", "tracklist.csv"), encoding="utf-8-sig") as fh:
            files = fh.read()
        self.assertIn("02 - B - Deux.mp3", files)       # rekordbox sync reads these rows
        self.assertNotIn("02 - B - Two.mp3", files)
        self.assertEqual(self.split(), ["bbbbbbbbbbb"])

    def test_two_mixes_with_the_same_name_keep_each_others_tracks(self):
        # another video with the same title: both mixes' tracks go to one folder
        self.add_mix("ddddddddddd", "Mix One (again)", "Mix One", ["00:00 E - Five", "03:00 F - Six"])
        self.assertEqual(self.split(), sorted([*self.MIXES, "ddddddddddd"]))
        for name in ("01 - A - One.mp3", "02 - B - Two.mp3", "01 - E - Five.mp3", "02 - F - Six.mp3"):
            self.assertTrue(os.path.exists(self.track("Mix One", name)), name)
        self.assertEqual(self.split(), [])                  # nor does each run split them again
        self.write_tracklist("ddddddddddd", "Mix One", ["00:00 E - Five", "03:00 F - Seven"])
        self.assertEqual(self.split(), ["ddddddddddd"])
        self.assertFalse(os.path.exists(self.track("Mix One", "02 - F - Six.mp3")))    # its own old name goes
        self.assertTrue(os.path.exists(self.track("Mix One", "02 - F - Seven.mp3")))
        self.assertTrue(os.path.exists(self.track("Mix One", "02 - B - Two.mp3")))     # the other mix's stay
        self.assertEqual(self.split(), [])

    def test_a_forced_split_stopped_partway_is_split_again(self):
        self.split()
        with self.assertRaises(RuntimeError):     # its key is unchanged, but its files were being replaced
            self.split(force=True, stop=("aaaaaaaaaaa",))
        self.assertIn("aaaaaaaaaaa", self.split())

    def test_a_split_stopped_partway_is_split_again_without_a_record(self):
        self.split()
        os.remove(os.path.join(self.root, "_mixarchive", "splits.json"))     # as an older mixarchive left it,
        os.remove(self.track("Mix Two", "01 - C - Three.mp3"))               # with a file missing
        with self.assertRaises(RuntimeError):     # every file is newer than its inputs now: dates can't tell
            self.split(stop=("bbbbbbbbbbb",))
        self.assertEqual(self.split(), ["bbbbbbbbbbb"])


if __name__ == "__main__":
    unittest.main()
