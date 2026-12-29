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
        self.assertEqual([(o["format"], o["exists"], o["rekordbox"]) for o in col["outputs"]],
                         [("MP3 320", True, True), ("FLAC", False, False)])        # only the MP3s go to rekordbox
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

    def test_only_listed_places_can_be_opened_and_no_drive_is_scanned_for_it(self):
        with mock.patch.object(places, "find_sticks", side_effect=AssertionError("no drive scan")), \
                mock.patch.object(places.shutil, "disk_usage", side_effect=AssertionError("no drive sizes")):
            self.assertEqual(places.path_of("collection:jungle"), self.col)
            self.assertIsNone(places.path_of("C:\\Windows"))
            self.assertIsNone(places.path_of("collection:not-a-collection"))
            self.assertIsNone(places.path_of("stick:" + os.path.join(self.tmp.name, "no export here")))

    def test_odd_paths_in_settings_never_break_the_map(self):
        home = os.path.join(self.tmp.name, "home")
        os.makedirs(os.path.join(home, "Backup"))
        odd = {"backups": [{"name": "nothing", "to": None}, {"name": "a list", "to": ["A:/x"]}, "not a backup",
                           {"name": "home", "from": 5, "to": "~/Backup"}],
               "usb_mirror": 12, "stick_snapshots": ["x"]}
        with mock.patch.object(places, "settings", return_value=odd), \
                mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home}):
            found = {p["id"]: p for p in places.places(sticks=[])["places"]}
        self.assertEqual([k for k in found if k.startswith("backup:")], ["backup:3"])
        self.assertEqual(found["backup:3"]["path"], os.path.join(home, "Backup"))     # "~" as settings mean it
        self.assertTrue(found["backup:3"]["exists"])
        self.assertEqual(found["backup:3"]["source"], "")
        self.assertNotIn("usb-mirror", found)


class Destination(unittest.TestCase):
    def test_a_collection_says_where_its_files_go(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "_mixarchive"))
            with open(os.path.join(d, "_mixarchive", "collection.json"), "w") as fh:
                json.dump({"name": "x", "formats": ["mp3"], "originals_dir": "originals", "source": {"playlists": []}}, fh)
            info = gui.collection_info("x", d)
        self.assertEqual(info["originals"], os.path.join(d, "originals"))
        self.assertEqual(info["outputs"], [{"format": "MP3 320", "path": os.path.join(d, "split", "MP3 320"), "rekordbox": True}])

    def test_the_maps_sizes_come_from_the_last_overview_not_a_recount(self):
        fake = {"places": [{"id": "collection:x", "kind": "collection", "name": "x", "path": "/x", "exists": True}], "drives": []}
        with mock.patch.object(gui.places, "places", return_value=fake), \
                mock.patch.object(gui, "collection_info", side_effect=AssertionError("no recount")), \
                mock.patch.dict(gui._sizes, {"x": (310, 3_200_000_000)}):
            p = gui.where_things_live()["places"][0]
        self.assertEqual((p["tracks"], p["bytes"]), (310, 3_200_000_000))


if __name__ == "__main__":
    unittest.main()
