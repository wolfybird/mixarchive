import argparse
import contextlib
import io
import os
import sys
import sysconfig
import tempfile
import time
import unittest
from unittest import mock

from mixarchive import cli, updates, yt


class Versions(unittest.TestCase):
    def test_numbers_compare_as_numbers(self):
        self.assertTrue(updates.is_newer("0.3.10", "0.3.9"))
        self.assertTrue(updates.is_newer("2026.12.12", "2026.11.23"))
        self.assertFalse(updates.is_newer("2026.11.23", "2026.11.23"))
        self.assertFalse(updates.is_newer("0.3.5", "0.3.6"))

    def test_unknown_is_never_newer(self):
        self.assertFalse(updates.is_newer(None, "0.3.5"))
        self.assertFalse(updates.is_newer("0.3.6", None))


class Check(unittest.TestCase):
    """PyPI at most once a day, on request, or never when switched off; offline keeps what it knew."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.asked = []
        self.answers = {"mixarchive": "0.3.9", "yt-dlp": "2026.12.12"}
        for patch in (mock.patch.object(updates, "CACHE", os.path.join(self.tmp.name, "cache", "updates.json")),
                      mock.patch.object(updates, "latest", side_effect=self.latest),
                      mock.patch.object(updates, "ytdlp_version", return_value="2026.11.23"),
                      mock.patch.object(updates, "__version__", "0.3.5")):
            patch.start()
            self.addCleanup(patch.stop)

    def latest(self, name):
        self.asked.append(name)
        answer = self.answers[name]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def check(self, daily=True, **kw):
        return updates.check(s={"check_updates": daily, "ytdlp": "yt-dlp"}, **kw)

    def test_it_asks_once_a_day(self):
        st = self.check()
        self.assertEqual(self.asked, ["mixarchive", "yt-dlp"])
        self.assertEqual(st["mixarchive"], {"current": "0.3.5", "latest": "0.3.9", "newer": True})
        self.assertEqual(st["ytdlp"], {"current": "2026.11.23", "latest": "2026.12.12", "newer": True})
        self.check()
        self.assertEqual(len(self.asked), 2)                 # the day's answer counts
        with mock.patch.object(updates.time, "time", return_value=time.time() + updates.DAY + 60):
            self.check()
        self.assertEqual(len(self.asked), 4)                 # a day later: asked again

    def test_check_now_always_asks(self):
        self.check()
        self.check(force=True)
        self.assertEqual(len(self.asked), 4)

    def test_switched_off_it_asks_only_when_told(self):
        st = self.check(daily=False)
        self.assertEqual(self.asked, [])
        self.assertFalse(st["enabled"])
        self.check(daily=False, force=True)
        self.assertEqual(len(self.asked), 2)

    def test_without_network_it_never_asks(self):
        self.check(network=False)
        self.assertEqual(self.asked, [])

    def test_a_damaged_cache_counts_as_none(self):
        os.makedirs(os.path.dirname(updates.CACHE))
        with open(updates.CACHE, "w") as fh:
            fh.write('{"checked": 1, "mixarch')                       # two writers' bytes, say
        st = self.check()
        self.assertEqual(st["mixarchive"]["latest"], "0.3.9")       # asked again, and rewritten
        self.assertEqual(updates._read_cache()["mixarchive"], "0.3.9")
        self.assertEqual([f for f in os.listdir(os.path.dirname(updates.CACHE)) if f.endswith(".tmp")], [])

    def test_offline_it_says_so_and_keeps_what_it_knew(self):
        self.check()
        self.answers["yt-dlp"] = OSError("no network")
        st = self.check(force=True)
        self.assertIn("PyPI didn't answer", st["error"])
        self.assertEqual(st["ytdlp"]["latest"], "2026.12.12")


class UpdateCommands(unittest.TestCase):
    def test_the_apps_built_in_ytdlp_can_not_be_updated_in_place(self):
        with mock.patch.object(updates, "FROZEN", True):
            self.assertIsNone(updates.ytdlp_update_cmd({"ytdlp": "x"}))

    def test_this_environments_ytdlp_updates_with_this_python(self):
        own = os.path.join(os.path.dirname(sys.executable), "yt-dlp" + updates.EXE)
        cmd = updates.ytdlp_update_cmd({"ytdlp": own})
        self.assertEqual(cmd[1:5], ["-m", "pip", "install", "--upgrade"])
        self.assertEqual(cmd[-1], "yt-dlp[default]")

    def test_another_ytdlp_updates_only_in_its_virtual_environment(self):
        with tempfile.TemporaryDirectory() as d:
            folder = os.path.join(d, "env", "Scripts" if os.name == "nt" else "bin")
            os.makedirs(folder)
            exe = os.path.join(folder, "yt-dlp" + updates.EXE)
            self.assertIsNone(updates.ytdlp_update_cmd({"ytdlp": exe}))       # no Python there
            py = os.path.join(folder, "python" + updates.EXE)
            open(py, "w").close()
            # a system's or a package manager's Python (/usr/bin): pip mustn't change it
            self.assertIsNone(updates.ytdlp_update_cmd({"ytdlp": exe}))
            open(os.path.join(d, "env", "pyvenv.cfg"), "w").close()
            self.assertEqual(updates.ytdlp_update_cmd({"ytdlp": exe})[0], py)

    def test_a_pip_install_user_ytdlp_updates_with_user(self):
        exe = os.path.join(sysconfig.get_path("scripts", sysconfig.get_preferred_scheme("user")), "yt-dlp" + updates.EXE)
        in_user_site = mock.Mock(submodule_search_locations=[os.path.join(updates.site.getusersitepackages(), "yt_dlp")])
        with mock.patch.object(updates.site, "ENABLE_USER_SITE", True), \
                mock.patch.object(updates.importlib.util, "find_spec", return_value=in_user_site):
            cmd = updates.ytdlp_update_cmd({"ytdlp": exe})
        self.assertEqual(cmd[0], updates.console_python())
        self.assertIn("--user", cmd)
        with mock.patch.object(updates.site, "ENABLE_USER_SITE", False):     # a venv doesn't read it
            self.assertIsNone(updates.ytdlp_update_cmd({"ytdlp": exe}))

    def test_a_ytdlp_in_the_shared_user_folder_is_not_taken_for_this_ones(self):
        # ~/.local/bin is also pipx's and every other Python's: without this Python's own --user yt_dlp,
        # a yt-dlp there is someone else's (no update from here, and its version is asked of it)
        exe = os.path.join(sysconfig.get_path("scripts", sysconfig.get_preferred_scheme("user")), "yt-dlp" + updates.EXE)
        with mock.patch.object(updates.site, "ENABLE_USER_SITE", True), \
                mock.patch.object(updates.importlib.util, "find_spec", return_value=None):
            self.assertFalse(updates._own_ytdlp({"ytdlp": exe}))
            self.assertIsNone(updates.ytdlp_update_cmd({"ytdlp": exe}))

    def test_a_ytdlp_it_can_not_update_is_named(self):
        state = {"install": "pip", "mixarchive": {"newer": False}, "ytdlp": {"newer": True}}
        with mock.patch.object(updates, "ytdlp_update_cmd", return_value=None), \
                mock.patch.object(updates, "settings", return_value={"ytdlp": "/usr/bin/yt-dlp"}):
            how = updates.how_to_update(state)
        self.assertIn("/usr/bin/yt-dlp", how["ytdlp"])
        self.assertNotIn("settings.json", how["ytdlp"])

    def test_mixarchive_updates_itself_only_on_pip_and_pipx(self):
        self.enterContext(mock.patch.object(updates, "SELF_UPDATE", True))
        for kind, which, expect in (("app", None, None), ("clone", None, None), ("pipx", None, None),
                                    ("pipx", "/bin/pipx", ["/bin/pipx", "upgrade", "mixarchive"])):
            with mock.patch.object(updates, "install_kind", return_value=kind), \
                    mock.patch.object(updates.shutil, "which", return_value=which):
                self.assertEqual(updates.mixarchive_update_cmd(), expect, kind)
        with mock.patch.object(updates, "install_kind", return_value="pip"):
            self.assertEqual(updates.mixarchive_update_cmd()[-1], "mixarchive")

    def test_on_windows_it_says_what_to_run_once_mixarchive_is_closed(self):
        state = {"install": "pip", "mixarchive": {"newer": True}, "ytdlp": {"newer": False}}
        with mock.patch.object(updates, "SELF_UPDATE", False), mock.patch.object(updates, "install_kind", return_value="pip"):
            self.assertIsNone(updates.mixarchive_update_cmd())        # the running launcher can't be replaced
            how = updates.how_to_update(state)
        self.assertTrue(how["mixarchive"].startswith("close mixarchive, then run: "))
        self.assertIn("pip install --upgrade", how["mixarchive"])

    def test_the_rest_get_plain_words(self):
        state = {"install": "app", "mixarchive": {"newer": True}, "ytdlp": {"newer": True}}
        with mock.patch.object(updates, "FROZEN", True), mock.patch.object(updates, "install_kind", return_value="app"):
            how = updates.how_to_update(state)
        self.assertIn("download the new app", how["mixarchive"])
        self.assertIn("built in", how["ytdlp"])


class Upgrade(unittest.TestCase):
    STATE = {"mixarchive": {"current": "0.3.5", "latest": "0.3.5", "newer": False},
             "ytdlp": {"current": "2026.11.23", "latest": "2026.12.12", "newer": True},
             "checked": 1, "error": None, "enabled": True, "install": "clone"}

    def run_upgrade(self, **kw):
        a = argparse.Namespace(**{"check": False, "ytdlp": False, **kw})
        out = io.StringIO()
        with mock.patch.object(updates, "check", return_value=self.STATE), \
                mock.patch.object(updates, "ytdlp_update_cmd", return_value=["py", "-m", "pip", "install", "x"]), \
                mock.patch.object(updates, "ytdlp_version", return_value="2026.12.12"), \
                mock.patch("subprocess.run", return_value=mock.Mock(returncode=0)) as run, \
                contextlib.redirect_stdout(out):
            cli.cmd_upgrade(a)
        return run, out.getvalue()

    def test_check_only_looks(self):
        run, out = self.run_upgrade(check=True)
        run.assert_not_called()
        self.assertIn("2026.12.12 is out", out)

    def test_it_updates_ytdlp_with_pip(self):
        run, out = self.run_upgrade()
        run.assert_called_once_with(["py", "-m", "pip", "install", "x", "--disable-pip-version-check"])
        self.assertIn("yt-dlp is now 2026.12.12", out)


class OutdatedHint(unittest.TestCase):
    def setUp(self):
        yt._said_outdated = False
        self.addCleanup(setattr, yt, "_said_outdated", False)

    def test_yt_dlps_own_words_bring_the_hint_once(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            yt._maybe_outdated("ERROR: [youtube] x: Video unavailable\n")
            yt._maybe_outdated("ERROR: [youtube] x: nsig extraction failed: some JS changed\n")
            yt._maybe_outdated("Confirm you are on the latest version using  yt-dlp -U\n")
        self.assertEqual(out.getvalue().count("yt-dlp may be out of date"), 1)


if __name__ == "__main__":
    unittest.main()
