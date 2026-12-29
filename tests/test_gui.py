import http.client
import json
import threading
import unittest
from unittest import mock
from urllib.parse import parse_qs, quote, urlparse

from mixarchive import gui


class RekordboxVersion(unittest.TestCase):
    def test_the_newest_version_sorts_last_also_past_9(self):
        paths = [r"C:\Program Files\Pioneer\rekordbox 7.10.1\rekordbox.exe",
                 r"C:\Program Files\Pioneer\rekordbox 7.9.2\rekordbox.exe",
                 r"C:\Program Files\Pioneer\rekordbox 6.8.5\rekordbox.exe"]
        self.assertEqual(sorted(paths, key=gui._version)[-1], paths[0])
        self.assertEqual(gui._version("/Applications/rekordbox 7/rekordbox.app"), (7,))


class Server(unittest.TestCase):
    """The GUI's server answers only its own host names and requests with the run's token, and
    answers a malformed request instead of dropping the connection."""

    @classmethod
    def setUpClass(cls):
        with mock.patch.object(gui.RekordboxStatus, "refresh"):       # no `files status` run in a test
            cls.server, address, _ = gui.make_server(8790)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        url = urlparse(address)
        cls.port, cls.token = url.port, parse_qs(url.query)["t"][0]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def get(self, path, token=None, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Host": host or f"127.0.0.1:{self.port}"}
        if token is not None:
            headers["X-Token"] = token
        conn.request("GET", path, headers=headers)
        status = conn.getresponse().status
        conn.close()
        return status

    def post(self, path, body):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("POST", path, body=json.dumps(body), headers={
            "Host": f"127.0.0.1:{self.port}", "X-Token": self.token, "Content-Type": "application/json"})
        r = conn.getresponse()
        status, data = r.status, r.read()
        conn.close()
        return status, json.loads(data or b"{}")

    def get_json(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", path, headers={"Host": f"127.0.0.1:{self.port}", "X-Token": self.token})
        r = conn.getresponse()
        status, data = r.status, json.loads(r.read() or b"{}")
        conn.close()
        return status, data

    def test_the_about_panel_gets_its_facts_without_asking_pypi(self):
        with mock.patch.object(gui.updates, "latest", side_effect=AssertionError("no network here")):
            status, about = self.get_json("/api/about")
        self.assertEqual(status, 200)
        for key in ("version", "python", "install", "data_folder", "data_folder_from", "collections", "updates",
                    "can_update", "releases"):
            self.assertIn(key, about)
        self.assertEqual(about["updates"]["mixarchive"]["current"], about["version"])

    def test_the_daily_check_switch_takes_true_or_false_only(self):
        saved = []
        with mock.patch.object(gui, "save_setting", side_effect=lambda k, v: saved.append((k, v))):
            self.assertEqual(self.post("/api/updates/daily", {"on": "no"})[0], 400)
            self.assertEqual(self.post("/api/updates/daily", {"on": False})[0], 200)
        self.assertEqual(saved, [("check_updates", False)])

    def test_the_map_lists_the_places(self):
        with mock.patch.object(gui.places, "find_sticks", return_value=[]):
            status, found = self.get_json("/api/places")
        self.assertEqual(status, 200)
        self.assertIn("data", [p["id"] for p in found["places"]])
        self.assertTrue(found["drives"])

    def test_only_a_place_on_the_map_opens(self):
        with mock.patch.object(gui.places, "find_sticks", return_value=[]), \
                mock.patch.object(gui, "open_folder") as opened:
            self.assertEqual(self.post("/api/open", {"what": "place", "id": "C:\\Windows"})[0], 400)
            opened.assert_not_called()

    def test_the_window_may_run_upgrade(self):
        self.assertIn("upgrade", gui.COMMANDS)

    def test_the_token_opens_the_api(self):
        self.assertEqual(self.get("/api/job", self.token), 200)
        self.assertEqual(self.get("/api/job?from=0", self.token, host=f"localhost:{self.port}"), 200)

    def test_no_token_or_a_wrong_one_is_refused(self):
        self.assertEqual(self.get("/api/job"), 403)
        wrong = ("y" if self.token[0] == "x" else "x") + self.token[1:]     # never the token itself
        self.assertEqual(self.get("/api/job", wrong), 403)

    def test_a_token_with_other_than_ascii_is_refused_not_dropped(self):
        self.assertEqual(self.get("/api/job", "\u00e9" + self.token[1:]), 403)

    def test_another_host_name_is_refused(self):           # DNS rebinding
        self.assertEqual(self.get("/api/job", self.token, host=f"evil.example:{self.port}"), 403)

    def test_a_line_number_that_isnt_one_is_a_bad_request(self):
        for bad in ("abc", "-1", "\u00b2"):
            self.assertEqual(self.get("/api/job?from=" + quote(bad), self.token), 400, bad)


if __name__ == "__main__":
    unittest.main()
