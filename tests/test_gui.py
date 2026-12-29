import http.client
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
