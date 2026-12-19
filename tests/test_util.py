import os
import sys
import tempfile
import unittest
from unittest import mock

from mixarchive import util


class PyrekordboxHint(unittest.TestCase):
    def test_up_to_314_it_comes_with_mixarchive(self):
        self.assertTrue(util.pyrekordbox_hint((3, 14)).startswith("it comes with mixarchive; put it back with: "))

    def test_from_315_it_says_why_and_both_ways_out(self):
        hint = util.pyrekordbox_hint((3, 15))
        self.assertIn("on Python 3.15 mixarchive installs without it", hint)
        self.assertIn("pipx install --python 3.14 mixarchive", hint)
        self.assertIn('-m pip install "mixarchive[rekordbox]"', hint)
        self.assertIn("3.16", util.pyrekordbox_hint((3, 16)))


class Standalone(unittest.TestCase):
    """The standalone app (packaging/) runs itself for yt-dlp and its jobs, keeps its data in
    the app-data folder, and is put back by downloading it again."""

    def test_a_pip_install_runs_ytdlps_own_program(self):
        self.assertEqual(util.ytdlp_cmd({"ytdlp": "/env/bin/yt-dlp"}), ["/env/bin/yt-dlp"])

    def test_the_app_runs_the_ytdlp_built_into_it(self):
        with mock.patch.object(util, "FROZEN", True), \
                mock.patch.object(util, "console_python", return_value="/app/mixarchive"):
            self.assertEqual(util.ytdlp_cmd({"ytdlp": "/app/mixarchive"}), ["/app/mixarchive", "-m", "yt_dlp"])
            # unless settings.json names another yt-dlp
            self.assertEqual(util.ytdlp_cmd({"ytdlp": "/opt/yt-dlp"}), ["/opt/yt-dlp"])

    @unittest.skipUnless(os.name == "nt", "Windows has a windowed and a console program")
    def test_on_windows_the_window_runs_jobs_with_the_console_program(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("mixarchive.exe", "mixarchive-cli.exe"):
                open(os.path.join(d, name), "w").close()
            with mock.patch.object(util, "FROZEN", True):
                for exe in ("mixarchive.exe", "mixarchive-cli.exe"):
                    with mock.patch.object(sys, "executable", os.path.join(d, exe)):
                        self.assertEqual(util.console_python(), os.path.join(d, "mixarchive-cli.exe"))

    def test_the_apps_data_is_never_in_its_own_folder(self):
        env = {k: v for k, v in os.environ.items() if k != "MIXARCHIVE_HOME"}
        with mock.patch.object(util, "FROZEN", True), mock.patch.dict(os.environ, env, clear=True):
            home = util._data_dir()
        self.assertNotEqual(home, os.path.dirname(util.PKG_DIR))
        self.assertEqual(os.path.basename(home), "mixarchive")

    def test_it_is_put_back_by_downloading_it_again(self):
        with mock.patch.object(util, "FROZEN", True):
            self.assertIn(util.RELEASES, util.reinstall_hint())


if __name__ == "__main__":
    unittest.main()
