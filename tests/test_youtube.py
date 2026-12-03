import io
import os
import tempfile
import unittest
from unittest import mock

from mixarchive import cli, yt

BOT = ("ERROR: [youtube] fTthJPBDvvM: Sign in to confirm you\u2019re not a bot. Use --cookies-from-browser or "
       "--cookies for the authentication. See  https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp"
       "  for how to manually pass cookies. Also see  https://github.com/yt-dlp/yt-dlp/wiki/Extractors"
       "#exporting-youtube-cookies  for tips on effectively exporting YouTube cookies\n")
AGE = ("ERROR: [youtube] abcdefghijk: Sign in to confirm your age. This video may be inappropriate for some users. "
       "Use --cookies-from-browser or --cookies for the authentication.\n")


def plain(**extra):
    return {"ytdlp": "yt-dlp", "youtube_cookies_browser": "", "youtube_cookies_file": "",
            "fetch_limit": 100, "slow_from": 10, **extra}


class FakePopen:
    """yt-dlp in a batch: prints these lines, then exits 1."""
    lines = []

    def __init__(self, *a, **k):
        self.stdout, self.killed, self.returncode = iter(self.lines), False, None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def kill(self):
        self.killed = True
        FakePopen.last = self

    def wait(self):
        self.returncode = 1
        return 1


class BotCheck(unittest.TestCase):
    def test_matches_the_bot_check_and_the_rate_limit_only(self):
        self.assertTrue(yt.BOT_CHECK.search(BOT))
        self.assertTrue(yt.BOT_CHECK.search("Video unavailable. This content isn't available, try again later."))
        self.assertFalse(yt.BOT_CHECK.search(AGE))
        self.assertFalse(yt.BOT_CHECK.search("ERROR: [youtube] abcdefghijk: Video unavailable"))

    def test_error_line_keeps_only_the_reason(self):
        self.assertTrue(yt.error_line("[youtube] x\n" + AGE).startswith("Sign in to confirm your age."))

    def test_a_batch_stops_at_the_first_bot_check(self):
        FakePopen.lines = ["[youtube] Extracting URL: aaaaaaaaaaa\n", BOT,
                           "[youtube] Extracting URL: bbbbbbbbbbb\n"]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(yt, "settings", return_value=plain()), \
                mock.patch.object(yt.subprocess, "Popen", FakePopen), mock.patch("sys.stdout", io.StringIO()):
            log = os.path.join(d, "fetch.log")
            with self.assertRaises(yt.Blocked) as caught:
                yt._run(["-a", "batch.txt"], log=log, total=2)
            self.assertTrue(FakePopen.last.killed)
            with open(log, encoding="utf-8") as fh:
                self.assertNotIn("bbbbbbbbbbb", fh.read())     # the next video was never asked for
        self.assertIn("not a bot", str(caught.exception))

    def test_blocked_is_not_a_runtime_error(self):
        # resolve and fetch catch RuntimeError to skip one bad video: the bot check must get past them
        self.assertFalse(issubclass(yt.Blocked, RuntimeError))

    def test_a_single_request_raises_it_too(self):
        done = mock.Mock(returncode=1, stdout="", stderr=BOT)
        with mock.patch.object(yt, "settings", return_value=plain()), \
                mock.patch.object(yt.subprocess, "run", return_value=done):
            with self.assertRaises(yt.Blocked):
                yt._run(["--print", "%(title)s", "--", "fTthJPBDvvM"], check=True)


class SignIn(unittest.TestCase):
    def test_cookie_options(self):
        self.assertEqual(yt.sign_in(plain()), [])
        self.assertEqual(yt.sign_in(plain(youtube_cookies_browser="firefox:C:\\p\\a1.youtube")),
                         ["--cookies-from-browser", "firefox:C:\\p\\a1.youtube"])
        self.assertEqual(yt.sign_in(plain(youtube_cookies_file="c.txt")), ["--cookies", "c.txt"])

    def test_a_browser_alone_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            yt.browser_spec("firefox")
        self.assertIn("main account", str(caught.exception))
        with self.assertRaises(ValueError):
            yt.browser_spec("netscape:youtube")

    def test_a_firefox_profile_name_becomes_its_folder(self):
        with tempfile.TemporaryDirectory() as d:
            folder = os.path.join(d, "a1b2c3d4.youtube")
            os.mkdir(folder)
            with mock.patch.object(yt, "firefox_profiles", return_value={"default-release": d, "YouTube": folder}):
                spec = yt.browser_spec("firefox:youtube")
                self.assertEqual(spec, "firefox:" + folder)
                self.assertEqual(yt.signed_in_as(plain(youtube_cookies_browser=spec)), "Firefox profile youtube")
                with self.assertRaises(ValueError) as caught:
                    yt.browser_spec("firefox:spare")
                self.assertIn("default-release", str(caught.exception))     # it lists the ones there are


class Resolve(unittest.TestCase):
    def test_mixes_skipped_during_a_bot_check_are_looked_at_again(self):
        # what 0.3.2 saved: the last 80 characters of the bot check's error
        self.assertTrue(cli._bot_checked("unavailable: ors#exporting-youtube-cookies  for tips on effe"))
        self.assertFalse(cli._bot_checked("unavailable: Video unavailable. This video has been removed"))
        self.assertFalse(cli._bot_checked("archived in dnb-jungle-future"))


class Limits(unittest.TestCase):
    def test_the_run_cap_spans_collections(self):
        with mock.patch.object(cli, "_budget", []), \
                mock.patch("mixarchive.util.settings", return_value=plain(fetch_limit=5)):
            self.assertEqual(cli._allowance(3), 3)
            self.assertEqual(cli._allowance(4), 2)      # the next collection gets what's left
            self.assertEqual(cli._allowance(1), 0)

    def test_no_cap(self):
        with mock.patch.object(cli, "_budget", []), \
                mock.patch("mixarchive.util.settings", return_value=plain(fetch_limit=0)):
            self.assertEqual(cli._allowance(10_000), 10_000)

    def test_big_batches_go_slow(self):
        self.assertFalse(yt.slow(9, plain()))
        self.assertTrue(yt.slow(10, plain()))
        self.assertFalse(yt.slow(500, plain(slow_from=0)))


if __name__ == "__main__":
    unittest.main()
