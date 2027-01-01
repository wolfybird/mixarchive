import json
import os
import tempfile
import unittest
from unittest import mock

from mixarchive import cli, yt

IP = "203.0.113.7"      # a documentation address (RFC 5737), never a real one
LINK = f"https://rr3---sn-abc.googlevideo.com/videoplayback?expire=1&ip={IP}&id=o-x&itag=251&sig=x"


def info():
    """An info.json as yt-dlp writes it, cut down: the fields mixarchive reads, and the links."""
    return {
        "id": "abcdefghijk", "title": "A mix", "duration": 3600, "channel": "Someone", "album": "An album",
        "upload_date": "20240101", "release_year": 1997,
        "description": "Tracklist:\n00:00 One - First\n30:00 Two - Second",
        "thumbnail": "https://i.ytimg.com/vi/abcdefghijk/maxresdefault.jpg",
        "chapters": [{"start_time": 0, "title": "One - First"}, {"start_time": 1800, "title": "Two - Second"}],
        "comments": [{"text": "00:00 One - First"}],
        "heatmap": [{"start_time": 0, "value": 1}],
        "formats": [{"format_id": "251", "abr": 130.5, "acodec": "opus", "vcodec": "none", "ext": "webm",
                     "url": LINK, "http_headers": {"User-Agent": "x"}, "fragments": [{"url": LINK}],
                     "manifest_url": f"https://manifest.googlevideo.com/api/manifest/dash/ip/{IP}/id/x"}],
        "automatic_captions": {"en": [{"url": f"https://www.youtube.com/api/timedtext?v=abcdefghijk&ip={IP}"}]},
        "subtitles": {}, "url": LINK, "http_headers": {"User-Agent": "x"},
        "manifest_url": f"https://manifest.googlevideo.com/api/manifest/dash/ip/{IP}/id/x",
        "a_field_from_a_later_yt_dlp": {"link": LINK, "other": "kept"},
    }


class CleanedInfo(unittest.TestCase):
    """yt-dlp's info files keep links signed for the downloader's IP address: mixarchive drops them."""

    def test_no_link_with_the_address_is_left(self):
        self.assertNotIn(IP, json.dumps(yt.cleaned_info(info())))

    def test_everything_mixarchive_reads_is_kept(self):
        before, after = info(), yt.cleaned_info(info())
        for key in ("id", "title", "duration", "channel", "album", "upload_date", "release_year", "description",
                    "thumbnail", "chapters", "comments", "heatmap"):
            self.assertEqual(after[key], before[key], key)
        self.assertEqual(after["formats"], [{"format_id": "251", "ext": "webm", "acodec": "opus", "vcodec": "none",
                                             "abr": 130.5}])
        self.assertEqual(after["a_field_from_a_later_yt_dlp"], {"other": "kept"})
        self.assertEqual(cli._score(after), cli._score(before))      # the same pick of upload and tracklist

    def test_cleaning_twice_changes_nothing_more(self):
        once = yt.cleaned_info(info())
        self.assertEqual(yt.cleaned_info(once), once)


class CleanInfoFile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "abcdefghijk.info.json")
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(info(), fh)

    def tearDown(self):
        self.dir.cleanup()

    def read(self):
        with open(self.path, encoding="utf-8") as fh:
            return fh.read()

    def test_it_rewrites_the_file_once(self):
        size = os.path.getsize(self.path)
        changed, before, after = yt.clean_info(self.path)
        self.assertTrue(changed)
        self.assertEqual(before, size)
        self.assertLess(after, before)
        self.assertEqual(after, os.path.getsize(self.path))
        self.assertNotIn(IP, self.read())
        self.assertEqual(yt.clean_info(self.path), (False, after, after))

    def test_measuring_leaves_the_file_alone(self):
        text = self.read()
        changed, before, after = yt.clean_info(self.path, write=False)
        self.assertTrue(changed)
        self.assertLess(after, before)
        self.assertEqual(self.read(), text)

    def test_a_missing_or_broken_file_is_left_alone(self):
        self.assertIsNone(yt.clean_info(os.path.join(self.dir.name, "gone.info.json")))
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        self.assertIsNone(yt.clean_info(self.path))
        self.assertEqual(self.read(), "{not json")

    def test_a_batch_cleans_the_files_it_wrote_even_when_it_stops(self):
        def run(args, **kw):
            with open(self.path, "w", encoding="utf-8") as fh:      # yt-dlp writes the info file...
                json.dump(info(), fh)
            raise yt.Blocked("Sign in to confirm you're not a bot")  # ...then YouTube's bot check stops it
        with mock.patch.object(yt, "_run", side_effect=run), \
                mock.patch.object(yt, "settings", return_value={"ffmpeg": "ffmpeg", "slow_from": 0}), \
                mock.patch.object(yt, "ffmpeg_location", return_value=[]):
            with self.assertRaises(yt.Blocked):
                yt.download_batch(["abcdefghijk"], self.dir.name, self.dir.name, log=None)
        self.assertNotIn(IP, self.read())

    def test_a_batch_cleans_each_file_as_it_moves_on_to_the_next_video(self):
        # the GUI's Stop ends the batch's process at once, with no finally: by then a file must be clean
        second = os.path.join(self.dir.name, "bcdefghijkl.info.json")
        seen = {}

        def run(args, on_video=None, **kw):
            with open(second, "w", encoding="utf-8") as fh:     # yt-dlp is writing the second one...
                fh.write('{"formats": [')
            on_video(1)                                         # ...and is done with the first
            seen["first"] = self.read()
            with open(second, encoding="utf-8") as fh:
                seen["second"] = fh.read()
            return mock.Mock(returncode=0)
        with mock.patch.object(yt, "_run", side_effect=run), \
                mock.patch.object(yt, "settings", return_value={"ffmpeg": "ffmpeg", "slow_from": 0}), \
                mock.patch.object(yt, "ffmpeg_location", return_value=[]):
            yt.download_batch(["abcdefghijk", "bcdefghijkl"], self.dir.name, self.dir.name, log=None)
        self.assertNotIn(IP, seen["first"])
        self.assertEqual(seen["second"], '{"formats": [')     # never touched while it's being written

    def test_a_file_held_open_never_hides_the_batchs_outcome(self):
        with mock.patch.object(yt, "_run", side_effect=yt.Blocked("bot check")), \
                mock.patch.object(yt, "settings", return_value={"ffmpeg": "ffmpeg", "slow_from": 0}), \
                mock.patch.object(yt, "ffmpeg_location", return_value=[]), \
                mock.patch.object(yt, "save_json", side_effect=PermissionError("in use")):
            with self.assertRaises(yt.Blocked):             # not the PermissionError
                yt.download_batch(["abcdefghijk"], self.dir.name, self.dir.name, log=None)
        self.assertIn(IP, self.read())                      # left for `clean-info`


if __name__ == "__main__":
    unittest.main()
