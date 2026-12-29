import json
import os
import tempfile
import unittest
from unittest import mock

from mixarchive import gui, places


class Places(unittest.TestCase):
    """The map lists every place mixarchive knows of, on the drive it's on, and opens only those."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = self.tmp.name
        self.data, self.lib = os.path.join(d, "data"), os.path.join(d, "Library", "mixarchive")
        self.col = os.path.join(self.lib, "jungle")
        for folder in (self.data, os.path.join(self.col, "_mixarchive"), os.path.join(self.col, "split", "MP3 320")):
            os.makedirs(folder)
        open(os.path.join(self.data, "settings.json"), "w").close()
        with open(os.path.join(self.col, "_mixarchive", "collection.json"), "w") as fh:
            json.dump({"name": "jungle", "formats": ["mp3", "flac"], "originals_dir": "originals"}, fh)
        self.backup = os.path.join(d, "Backup")
        os.makedirs(self.backup)
        for patch in (mock.patch.object(places, "APP_DIR", self.data),
                      mock.patch.object(places, "library", return_value={"jungle": self.col}),
                      mock.patch.object(places, "library_root", return_value=self.lib),
                      mock.patch.object(places, "settings", return_value={
                          "backups": [{"name": "Library backup", "from": os.path.dirname(self.lib), "to": self.backup}],
                          "usb_mirror": os.path.join(d, "no stick backup here"), "stick_snapshots": ""})):
            patch.start()
            self.addCleanup(patch.stop)

    def test_every_place_it_knows_is_listed(self):
        found = places.places(sticks=[])
        by_id = {p["id"]: p for p in found["places"]}
        self.assertEqual(by_id["data"]["items"], ["settings.json"])
        self.assertEqual(by_id["library"]["path"], self.lib)
        col = by_id["collection:jungle"]
        self.assertEqual(col["originals"], os.path.join(self.col, "originals"))
        self.assertEqual([(o["format"], o["exists"]) for o in col["outputs"]], [("MP3 320", True), ("FLAC", False)])
        self.assertEqual(by_id["backup:0"]["source"], os.path.dirname(self.lib))
        self.assertFalse(by_id["usb-mirror"]["exists"])              # named in settings, not there
        self.assertNotIn("snapshots", by_id)                         # not set up: not on the map
        self.assertIn("rb-backups", by_id)

    def test_each_drive_comes_with_its_space(self):
        found = places.places(sticks=[])
        drive = places.drive_of(self.col)
        self.assertTrue(all(p["drive"] for p in found["places"]))
        info = next(d for d in found["drives"] if d["drive"] == drive)
        self.assertGreater(info["total"], 0)
        self.assertGreaterEqual(info["free"], 0)

    def test_sticks_plugged_in_are_on_it(self):
        stick = os.path.join(self.tmp.name, "stick")
        os.makedirs(stick)
        found = places.places(sticks=[stick])
        self.assertEqual([p["kind"] for p in found["places"] if p["kind"] == "stick"], ["stick"])

    def test_only_listed_places_can_be_opened(self):
        self.assertEqual(places.path_of("collection:jungle", sticks=[]), self.col)
        self.assertIsNone(places.path_of("C:\\Windows", sticks=[]))
        self.assertIsNone(places.path_of("collection:not-a-collection", sticks=[]))


class Destination(unittest.TestCase):
    def test_a_collection_says_where_its_files_go(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "_mixarchive"))
            with open(os.path.join(d, "_mixarchive", "collection.json"), "w") as fh:
                json.dump({"name": "x", "formats": ["mp3"], "originals_dir": "originals", "source": {"playlists": []}}, fh)
            info = gui.collection_info("x", d)
        self.assertEqual(info["originals"], os.path.join(d, "originals"))
        self.assertEqual(info["outputs"], [{"format": "MP3 320", "path": os.path.join(d, "split", "MP3 320")}])


if __name__ == "__main__":
    unittest.main()
