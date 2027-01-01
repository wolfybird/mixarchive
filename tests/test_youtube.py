import argparse
import io
import os
import subprocess
import tempfile
import unittest
from unittest import mock

from mixarchive import cli, yt

BOT = ("ERROR: [youtube] abcdefghijk: Sign in to confirm you\u2019re not a bot. Use --cookies-from-browser or "
       "--cookies for the authentication. See  https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp"
       "  for how to manually pass cookies. Also see  https://github.com/yt-dlp/yt-dlp/wiki/Extractors"
       "#exporting-youtube-cookies  for tips on effectively exporting YouTube cookies\n")
AGE = ("ERROR: [youtube] abcdefghijk: Sign in to confirm your age. This video may be inappropriate for some users. "
       "Use --cookies-from-browser or --cookies for the authentication.\n")
CAPTCHA = ("ERROR: [youtube] abcdefghijk: Video unavailable. YouTube is requiring a captcha challenge before "
           "playback\n")
NO_DB = "ERROR: could not find firefox cookies database in C:\\p\\a1.youtube\n"
LOCKED_DB = "ERROR: [Errno 13] Permission denied: 'C:\\\\p\\\\a1.youtube\\\\cookies.sqlite'\n"   # Firefox has it open


def plain(**extra):
    return {"ytdlp": "yt-dlp", "youtube_cookies_browser": "", "youtube_cookies_file": "",
            "fetch_limit": 100, "slow_from": 10, **extra}


def fake_popen(lines, out=()):
    """A stand-in for yt-dlp: lines on its stderr (or, for a batch's log, on stdout with the
    rest), out on its stdout; it exits 1. Returns the class to patch in and the runs it made."""
    runs = []

    class FakePopen:
        def __init__(self, cmd, stdout=None, stderr=None, **kw):
            merged = stderr == subprocess.STDOUT
            self.cmd, self.killed, self.returncode = cmd, False, None
            self.stdout = iter(list(lines) + list(out) if merged else list(out))
            self.stderr = None if merged else iter(list(lines))
            runs.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def kill(self):
            self.killed = True

        def wait(self):
            self.returncode = 1
            return 1

    return FakePopen, runs


def ytdlp(lines, out=(), **settings):
    """Patches for one test: settings.json as plain(**settings), and yt-dlp as fake_popen."""
    popen, runs = fake_popen(lines, out)
    return (mock.patch.object(yt, "settings", return_value=plain(**settings)),
            mock.patch.object(yt.subprocess, "Popen", popen), runs)


class BotCheck(unittest.TestCase):
    def test_matches_the_bot_check_the_rate_limit_and_the_captcha_only(self):
        self.assertTrue(yt.BOT_CHECK.search(BOT))
        self.assertTrue(yt.BOT_CHECK.search("Video unavailable. This content isn't available, try again later."))
        self.assertTrue(yt.BOT_CHECK.search(CAPTCHA))
        self.assertFalse(yt.BOT_CHECK.search(AGE))
        self.assertFalse(yt.BOT_CHECK.search("ERROR: [youtube] abcdefghijk: Video unavailable"))

    def test_only_error_lines_count(self):
        title = "[download] Destination: x\\Confirm You're Not A Bot (Mix) [abcdefghijk].opus\n"
        self.assertIsNone(yt._refusal(title, []))
        self.assertIsNone(yt._refusal("WARNING: [youtube] abcdefghijk: Sign in to confirm you're not a bot\n", []))
        self.assertIsInstance(yt._refusal(BOT, []), yt.Blocked)

    def test_error_line_keeps_only_the_reason(self):
        self.assertTrue(yt.error_line("[youtube] x\n" + AGE).startswith("Sign in to confirm your age."))
        self.assertEqual(yt.reason(yt.error_line(AGE)),
                         "Sign in to confirm your age. This video may be inappropriate for some users")

    def test_a_batch_stops_at_the_first_bot_check(self):
        conf, popen, runs = ytdlp(["[youtube] Extracting URL: aaaaaaaaaaa\n", BOT,
                                   "[youtube] Extracting URL: bbbbbbbbbbb\n"])
        with tempfile.TemporaryDirectory() as d, conf, popen, mock.patch("sys.stdout", io.StringIO()):
            log = os.path.join(d, "fetch.log")
            with self.assertRaises(yt.Blocked) as caught:
                yt._run(["-a", "batch.txt"], log=log, total=2)
            self.assertTrue(runs[0].killed)
            with open(log, encoding="utf-8") as fh:
                self.assertNotIn("bbbbbbbbbbb", fh.read())     # the next video was never asked for
        self.assertIn("not a bot", str(caught.exception))

    def test_a_batch_says_when_it_is_done_with_each_video(self):
        conf, popen, runs = ytdlp(["[youtube] Extracting URL: aaaaaaaaaaa\n", "[download] 100%\n",
                                   "[youtube] Extracting URL: bbbbbbbbbbb\n"])
        done = []

        def on_video(n):
            done.append(n)
            raise ValueError("a clean-up that fails")       # never stops the downloads
        with tempfile.TemporaryDirectory() as d, conf, popen, mock.patch("sys.stdout", io.StringIO()):
            yt._run(["-a", "batch.txt"], log=os.path.join(d, "fetch.log"), total=2, on_video=on_video)
        self.assertEqual(done, [0, 1])
        self.assertFalse(runs[0].killed)

    def test_a_batch_carries_on_past_a_title_that_says_it(self):
        conf, popen, runs = ytdlp(["[download] Destination: x\\Confirm You're Not A Bot [abcdefghijk].opus\n"])
        with tempfile.TemporaryDirectory() as d, conf, popen:
            yt._run(["-a", "batch.txt"], log=os.path.join(d, "fetch.log"))
        self.assertFalse(runs[0].killed)

    def test_blocked_is_not_a_runtime_error(self):
        # resolve and fetch catch RuntimeError to skip one bad video: the bot check must get past them
        self.assertFalse(issubclass(yt.Blocked, RuntimeError))
        self.assertTrue(issubclass(yt.SignInFailed, yt.Blocked))

    def test_a_single_request_raises_it_too(self):
        conf, popen, runs = ytdlp([BOT])
        with conf, popen, self.assertRaises(yt.Blocked):
            yt._run(["--print", "%(title)s", "--", "abcdefghijk"], check=True)

    def test_a_list_of_videos_stops_at_the_first_bot_check(self):
        gone = "ERROR: [youtube] aaaaaaaaaaa: Video unavailable. This video has been removed by the uploader\n"
        conf, popen, runs = ytdlp([gone, BOT, "ERROR: [youtube] ccccccccccc: Video unavailable\n"])
        with conf, popen, self.assertRaises(yt.Blocked):
            yt.videos(["aaaaaaaaaaa", "abcdefghijk", "ccccccccccc"])
        self.assertTrue(runs[0].killed)
        self.assertIn("ccccccccccc", next(runs[0].stderr))     # never read: yt-dlp was stopped before it

    def test_videos_keep_each_ones_reason(self):
        private = ("ERROR: [youtube] bbbbbbbbbbb: Private video. Sign in if you've been granted access to this "
                   "video. Use --cookies-from-browser or --cookies for the authentication.\n")
        conf, popen, runs = ytdlp([private], out=["aaaaaaaaaaa\t3600\tA channel\tA mix\n"])
        with conf, popen:
            got = yt.videos(["aaaaaaaaaaa", "bbbbbbbbbbb"])
        self.assertEqual(got[0]["duration"], 3600.0)
        self.assertIsNone(got[1]["duration"])
        self.assertEqual(got[1]["error"], "Private video. Sign in if you've been granted access to this video")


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
                self.assertEqual(yt.signed_in_as(plain(youtube_cookies_browser=spec)), "Firefox profile YouTube")
                with self.assertRaises(ValueError) as caught:
                    yt.browser_spec("firefox:spare")
                self.assertIn("default-release", str(caught.exception))     # it lists the ones there are
            with mock.patch.object(yt, "firefox_profiles", return_value={"spare": folder}):    # renamed since
                self.assertEqual(yt.signed_in_as(plain(youtube_cookies_browser=spec)), "Firefox profile spare")
            with mock.patch.object(yt, "firefox_profiles", return_value={}):                  # gone from the list
                self.assertEqual(yt.signed_in_as(plain(youtube_cookies_browser=spec)), "Firefox profile youtube")

    def test_cookies_it_cant_read_stop_the_run(self):
        conf, popen, runs = ytdlp([NO_DB], youtube_cookies_browser="firefox:C:\\p\\a1.youtube")
        with conf, popen, self.assertRaises(yt.SignInFailed):
            yt.playlist("https://www.youtube.com/@example/videos")
        conf, popen, runs = ytdlp([NO_DB])               # not signed in: just a failed call
        with conf, popen, self.assertRaises(RuntimeError):
            yt.playlist("https://www.youtube.com/@example/videos")

    def test_a_profile_firefox_has_open_stops_the_run_and_says_to_close_it(self):
        conf, popen, runs = ytdlp([LOCKED_DB], youtube_cookies_browser="firefox:C:\\p\\a1.youtube")
        with conf, popen, self.assertRaises(yt.SignInFailed) as caught:
            yt.playlist("https://www.youtube.com/@example/videos")
        self.assertIn("close its window", yt.cookies_hint(str(caught.exception)))
        self.assertIn("still there?", yt.cookies_hint(yt.error_line(NO_DB)))

    def youtube(self, state, why="why", browser="firefox:youtube", **saved_now):
        """`mixarchive youtube [--browser BROWSER] --test` with the test going (state, why), and
        settings.json as plain(**saved_now): the settings it saved, its exit code, what it said."""
        args = argparse.Namespace(off=False, browser=browser, cookies=None, test=True)
        saved, out = {}, io.StringIO()
        with mock.patch.object(yt, "browser_spec", return_value="firefox:C:\\p\\a1.youtube"), \
                mock.patch.object(yt, "test_sign_in", return_value=(state, why)), \
                mock.patch("mixarchive.util.settings", return_value=plain(**saved_now)), \
                mock.patch.object(yt, "settings", return_value=plain(**saved_now)), \
                mock.patch("mixarchive.util.save_setting", side_effect=saved.__setitem__), \
                mock.patch("sys.stdout", out):
            try:
                cli.cmd_youtube(args)
                code = 0
            except SystemExit as e:
                code = e.code
        return saved, code, out.getvalue()

    def test_a_sign_in_is_saved_only_if_yt_dlp_can_use_it(self):
        self.assertEqual(self.youtube("failed")[:2], ({}, 1))  # e.g. cookies it can't read: kept as it was
        saved, code, _ = self.youtube("ok")
        self.assertEqual((saved["youtube_cookies_browser"], code), ("firefox:C:\\p\\a1.youtube", 0))
        saved, code, said = self.youtube("blocked")            # it signs in; YouTube still asks
        self.assertEqual((saved["youtube_cookies_browser"], code), ("firefox:C:\\p\\a1.youtube", 1))
        self.assertIn("The sign-in works", said)

    def test_a_locked_profile_says_to_close_firefox(self):
        saved, code, said = self.youtube("failed", why=yt.error_line(LOCKED_DB))
        self.assertEqual((saved, code), ({}, 1))
        self.assertIn("not saved: Firefox seems to have that profile open", said)

    def test_testing_with_nothing_set_up_says_so(self):
        saved, code, said = self.youtube("blocked", browser=None)
        self.assertEqual((saved, code), ({}, 1))
        self.assertIn("No spare account is set up yet", said)
        self.assertNotIn("sign-in works", said)
        _, _, said = self.youtube("blocked", browser=None, youtube_cookies_browser="firefox:C:\\p\\a1.youtube")
        self.assertIn("asks the spare account too", said)
        self.assertNotIn("No spare account", said)


class Resolve(unittest.TestCase):
    def test_videos_skipped_during_a_bot_check_are_looked_at_again(self):
        # what 0.3.2 saved: the last 80 characters of the error, for the bot check and the rate limit,
        # and plain "unavailable" for a pick yt-dlp couldn't read
        self.assertTrue(cli._bot_checked("unavailable: ors#exporting-youtube-cookies  for tips on effe"))
        self.assertTrue(cli._bot_checked("unavailable: ub.com/yt-dlp/yt-dlp/wiki/Extractors#this-content-isnt-"
                                         "available-try-again-later"))
        self.assertTrue(cli._bot_checked("unavailable"))
        self.assertFalse(cli._bot_checked("unavailable: Video unavailable. This video has been removed"))
        self.assertFalse(cli._bot_checked("archived in dnb-jungle-future"))

    def test_after_one_more_look_the_reason_is_kept(self):
        c = mock.Mock(config={"min_sec": 60, "max_sec": 43200, "mix_min_sec": 1200})
        gone = {"id": "abcdefghijk", "duration": None, "title": "[Unavailable video]",
                "error": "Sign in to confirm your age. This video may be inappropriate for some users"}
        for e in (gone, {**gone, "error": ""}, {**gone, "error": "", "title": "[Private video]", "duration": 5}):
            kind, why = cli._classify(c, e, None, {})
            self.assertEqual(kind, "skip")
            self.assertTrue(why.startswith("unavailable: "), why)
            self.assertFalse(cli._bot_checked(why), why)          # so it isn't looked at again


class Update(unittest.TestCase):
    def test_a_bot_check_stops_the_rest_but_still_syncs_what_was_done(self):
        ran = []

        def pipeline(a):
            ran.append(a.collection)
            if a.collection == "b":
                raise yt.Blocked("Sign in to confirm you're not a bot")

        with mock.patch.object(cli, "library", return_value={"a": "A", "b": "B", "c": "C"}), \
                mock.patch.object(cli, "_pipeline", side_effect=pipeline), \
                mock.patch.object(cli, "_sync_update") as sync, mock.patch("sys.stdout", io.StringIO()):
            with self.assertRaises(yt.Blocked):
                cli.cmd_update(argparse.Namespace(collections=None, jobs=1, no_rbsync=False))
        self.assertEqual(ran, ["a", "b"])
        sync.assert_called_once()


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

    def test_downloads_that_keep_failing_go_last(self):
        with tempfile.TemporaryDirectory() as d:
            c = mock.Mock(p=lambda *parts: os.path.join(d, *parts))
            fails = cli._failures(c)
            cli._tried(c, fails, ok=["aaaaaaaaaaa"], failed=["bbbbbbbbbbb"])
            fails = cli._failures(c)                        # kept for the next run
            self.assertEqual(sorted(["ccccccccccc", "bbbbbbbbbbb", "aaaaaaaaaaa"], key=lambda v: (fails.get(v, 0), v)),
                             ["aaaaaaaaaaa", "ccccccccccc", "bbbbbbbbbbb"])
            cli._tried(c, fails, ok=["bbbbbbbbbbb"])
            self.assertEqual(cli._failures(c), {})


if __name__ == "__main__":
    unittest.main()
