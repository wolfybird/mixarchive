"""Browser GUI: `mixarchive gui` serves gui.html on 127.0.0.1 and opens it.

The GUI runs the CLI's own commands (one at a time, output streamed into the page) and
reads collection state straight from the collection folders, so the two never disagree.
Only this machine can reach the server, and every request must carry the random token
from the address it opens with (another web page can't drive it).
"""
import glob
import json
import os
import platform
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from . import __version__, places, rbxml, singles, skins, updates, yt
from .collection import Collection, library, library_root
from .split import FORMATS
from .util import (APP_DIR, NO_WINDOW, PKG_DIR, RELEASES, console_python, install_kind, reinstall_hint,
                   rekordbox_running, save_setting)

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gui.html")
# the GUI's designs (hybrid is the default; "/" is the classic page, which has the skins); they
# share the /api endpoints, and radio / panel / hybrid share skin.js
DEFAULT_PAGE = "classic"
PAGE_NAMES = {"hybrid": "/hybrid", "radio": "/radio", "panel": "/panel", "music": "/music", "classic": "/"}
PAGES = {"/": ("gui.html", "text/html"), "/music": ("gui_music.html", "text/html"),
         "/radio": ("gui_radio.html", "text/html"), "/panel": ("gui_panel.html", "text/html"),
         "/hybrid": ("gui_hybrid.html", "text/html"), "/skin.js": ("gui_skin.js", "text/javascript"),
         "/progress.js": ("gui_progress.js", "text/javascript"), "/about.js": ("gui_about.js", "text/javascript"),
         "/places.js": ("gui_places.js", "text/javascript"), "/brand.js": ("gui_brand.js", "text/javascript")}
COMMANDS = {"add", "update", "run", "resolve", "tracklists", "fetch", "art", "split", "status",
            "verify", "rbsync", "files", "merge", "list", "monitor", "youtube", "upgrade"}
MONITOR_REPORT = os.path.join(APP_DIR, "cache", "monitor", "report.json")    # rbmonitor.py writes it
REKORDBOX_EXE = (r"C:\Program Files\Pioneer\rekordbox *\rekordbox.exe" if os.name == "nt"
                 else "/Applications/rekordbox */rekordbox.app")


class Job:
    """The one command running (or last run), with its output."""

    def __init__(self, on_done):
        self.proc, self.args, self.lines, self.code = None, None, [], None
        self.started = self.ended = self.close_asked = None
        self.lock, self.on_done = threading.Lock(), on_done

    @property
    def running(self):
        return self.proc is not None and self.code is None

    def start(self, args):
        with self.lock:
            if self.running:
                return False
            self.args, self.lines, self.code = args, [], None
            self.started, self.ended, self.close_asked = time.time(), None, None
            self.proc = subprocess.Popen(
                # -u: -I ignores PYTHONUNBUFFERED, and without it output arrives in 8 KB chunks
                [console_python(), "-I", "-u", "-m", "mixarchive", *args], cwd=APP_DIR,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW,
                start_new_session=os.name != "nt", env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1"))
            threading.Thread(target=self._pump, daemon=True).start()
            return True

    def _pump(self):
        for line in self.proc.stdout:
            self.lines.append(line.rstrip("\r\n").split("\r")[-1])
        self.code = self.proc.wait()
        self.ended = time.time()
        self.on_done(self.args)

    def stop(self):
        if self.running:      # the whole tree: yt-dlp / ffmpeg / rbvenv children too
            if os.name != "nt":   # the child leads its own process group (start_new_session)
                try:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                except ProcessLookupError:   # it ended between the check and the kill
                    pass
                return
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)],
                           capture_output=True, creationflags=NO_WINDOW)

    def state(self, since=0):
        return {"args": self.args, "running": self.running, "code": self.code,
                "started": self.started, "ended": self.ended,
                # a refused close matters only while that command runs (pages compare it on load)
                "close_asked": self.close_asked if self.running else None,
                "total": len(self.lines), "lines": self.lines[since:]}


class RekordboxStatus:
    """`files status --json` (about 5 s), refreshed in the background on request."""

    def __init__(self):
        self.data, self.error, self.at, self.loading = None, None, None, False
        self.lock = threading.Lock()

    def refresh(self):
        with self.lock:
            if self.loading:
                return
            self.loading = True
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        try:
            r = subprocess.run([console_python(), "-I", "-m", "mixarchive", "files", "status", "--json"],
                               cwd=APP_DIR, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", creationflags=NO_WINDOW)
            line = (r.stdout.strip().splitlines() or [""])[-1]
            if r.returncode or not line.startswith("{"):
                raise RuntimeError((r.stderr or r.stdout).strip()[-400:] or "no output")
            self.data, self.error = json.loads(line), None
        except Exception as e:          # shown in the page; the rest of the GUI still works
            self.error = str(e)
        self.at, self.loading = time.time(), False

    def state(self):
        return {"status": self.data, "error": self.error, "at": self.at, "loading": self.loading}


def collection_info(name, root):
    c = Collection(root)
    src = c.config["source"]
    if "local_dir" in src:
        kind, links = "local folder", [src["local_dir"]]
    else:
        links = c.playlists() + [f"https://youtu.be/{v}" for v in c.videos()]
        kind = ("label" if c.config.get("label") else "picks" if not c.playlists()
                else "playlist" if all("list=" in u for u in c.playlists()) else "channel")
    mixes = [s for s in c.sources if s.get("kind", "mix") == "mix"]
    rows = singles.read(c.p("tracks.csv"))
    playlists = []
    for pl, files in rbxml.collection_files(c):
        playlists.append({"name": pl, "tracks": len(files), "bytes": sum(os.path.getsize(f) for f in files)})
    # where its files go: the originals, then a folder of tracks per format (their rekordbox
    # playlists are the "playlists" above)
    outputs = [{"format": FORMATS[f][0], "path": os.path.join(c.out_root, FORMATS[f][0]), "rekordbox": f == "mp3"}
               for f in c.config.get("formats") or ["mp3"] if f in FORMATS]     # rbsync / rbxml use the MP3s only
    return {"name": name, "root": root, "kind": kind, "label": c.config.get("label", ""),
            "originals": os.path.normpath(c.originals), "outputs": outputs,
            "genre": c.config.get("genre", ""), "links": links,
            "mixes": len(mixes),
            "mixes_fetched": sum(1 for s in mixes if c.original(s) and os.path.exists(c.original(s))),
            "skipped": sum(1 for s in c.sources if s.get("kind") == "skip"),
            "singles": dict(Counter(r["status"] for r in rows.values())),
            "playlists": playlists}


_sizes = {}      # collection name -> (tracks, bytes), from the last overview (the pages ask every 15 s)


def overview():
    out = []
    for name, root in library().items():
        try:
            info = collection_info(name, root)
            out.append(info)
            _sizes[name] = (sum(p["tracks"] for p in info["playlists"]), sum(p["bytes"] for p in info["playlists"]))
        except Exception as e:      # a half-made collection shouldn't hide the others
            out.append({"name": name, "root": root, "error": str(e)})
    try:            # the spare YouTube account yt-dlp signs in with, and Firefox's profiles to pick from
        youtube = {"signed_in": yt.signed_in_as(), "firefox_profiles": sorted(yt.firefox_profiles())}
    except Exception:
        youtube = {"signed_in": "", "firefox_profiles": []}
    return {"collections": out, "library_root": library_root(), "rekordbox_running": rekordbox_running(),
            "youtube": youtube}


def about(state=None):
    """The About panel: versions, how this copy is installed, where its data lives (two copies
    with different data folders look like lost collections), and the last update check
    (state: a fresh one; else the last answer, without asking PyPI)."""
    state = state or updates.check(network=False)
    home = os.path.normcase(APP_DIR)
    where = ("set by MIXARCHIVE_HOME" if os.environ.get("MIXARCHIVE_HOME")
             else "the clone's own folder" if home == os.path.normcase(os.path.dirname(PKG_DIR))
             else "this user's app-data folder")
    return {"version": __version__, "python": platform.python_version(), "install": install_kind(),
            "data_folder": APP_DIR, "data_folder_from": where, "collections": len(library()),
            "library_root": library_root(), "updates": state, "releases": RELEASES,
            "can_update": {"ytdlp": bool(updates.ytdlp_update_cmd()), "mixarchive": bool(updates.mixarchive_update_cmd())},
            "how": updates.how_to_update(state)}


def where_things_live():
    """The map in Library files and About: places.places(), with each collection's tracks and size
    as the last overview counted them (counting again would stat every split file)."""
    found = places.places()
    for p in found["places"]:
        if p["kind"] == "collection" and p["name"] in _sizes:
            p["tracks"], p["bytes"] = _sizes[p["name"]]
    return found


def daily_update_check():
    """At most once a day, in the background when the GUI opens (settings.json: check_updates)."""
    def run():
        try:
            updates.check()
        except Exception:       # offline or anything else: the About panel says when it last knew
            pass
    threading.Thread(target=run, daemon=True).start()


def journals():
    backups = os.path.join(os.path.dirname(library_root()), "_rekordbox backups")
    out = []
    for j in sorted(glob.glob(os.path.join(glob.escape(backups), "* files-*", "journal.csv")), reverse=True):
        with open(j, encoding="utf-8") as fh:
            n = max(0, sum(1 for _ in fh) - 1)
        out.append({"path": j, "name": os.path.basename(os.path.dirname(j)), "changes": n})
    return out


def _version(path):
    """(7, 10, 1) for a folder named "rekordbox 7.10.1": so 7.10 sorts after 7.9, as text wouldn't."""
    m = re.search(r"rekordbox (\d+(?:\.\d+)*)", path)
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def open_folder(folder):
    if os.name == "nt":
        os.startfile(folder)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", folder])


def open_rekordbox():
    exes = sorted(glob.glob(REKORDBOX_EXE), key=_version)
    if not exes:
        raise RuntimeError(f"rekordbox not found at {REKORDBOX_EXE}")
    subprocess.Popen(([] if os.name == "nt" else ["open"]) + [exes[-1]], close_fds=True)


def make_server(port=8765):
    """The GUI's server on the first free port from `port` -> (server, address, job)."""
    os.makedirs(APP_DIR, exist_ok=True)      # commands run in it; new on a fresh install
    token = secrets.token_urlsafe(18)
    rb = RekordboxStatus()
    job = Job(on_done=lambda args: rb.refresh() if args and args[0] in ("rbsync", "files", "update", "merge") else None)
    rb.refresh()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype if ctype.startswith("image/") else ctype + "; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")     # a skin's pictures are only ever pictures
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _allowed(self, url):
            # DNS rebinding: only our own host names; CSRF: only requests with the token
            if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return False
            in_address = url.path in PAGES or url.path.startswith("/skins/")     # pages and skin images
            given = (parse_qs(url.query).get("t") or [""])[0] if in_address else self.headers.get("X-Token", "")
            # as bytes: compare_digest refuses a str with other than ASCII in it, which a forged one may have
            return secrets.compare_digest(given.encode("utf-8", "replace"), token.encode())

        def do_GET(self):
            url = urlparse(self.path)
            if not self._allowed(url):
                return self._send(403, {"error": "forbidden"})
            q = parse_qs(url.query)
            if url.path in PAGES:
                name, ctype = PAGES[url.path]
                with open(os.path.join(os.path.dirname(PAGE), name), "rb") as fh:
                    return self._send(200, fh.read(), ctype)
            if url.path == "/api/overview":
                return self._send(200, {**overview(), "job": job.state(len(job.lines))})
            if url.path == "/api/rekordbox":
                if q.get("refresh"):
                    rb.refresh()
                return self._send(200, rb.state())
            if url.path == "/api/job":
                since = (q.get("from") or ["0"])[0]
                if not since.isascii() or not since.isdigit():
                    return self._send(400, {"error": "from= takes a line number"})
                return self._send(200, job.state(int(since)))
            if url.path == "/api/monitor":           # the last check (`mixarchive monitor` makes a new one)
                try:
                    with open(MONITOR_REPORT, encoding="utf-8") as fh:
                        return self._send(200, {"report": json.load(fh)})
                except (OSError, ValueError):
                    return self._send(200, {"report": None})
            if url.path == "/api/journals":
                return self._send(200, journals())
            if url.path == "/api/about":
                return self._send(200, about())
            if url.path == "/api/places":
                return self._send(200, where_things_live())
            if url.path == "/api/skins":
                try:
                    default = (skins.default_skin() or {}).get("id")
                except Exception:                   # no default skin, never a broken list
                    default = None
                return self._send(200, {"skins": skins.list_skins(), "default": default})
            if url.path.startswith("/skins/"):          # /skins/<id>/<picture>: a skin's own images
                parts = url.path.split("/")
                path = skins.asset(parts[2], unquote(parts[3])) if len(parts) == 4 else None
                if path:
                    with open(path, "rb") as fh:
                        return self._send(200, fh.read(), skins.asset_type(path))
            self._send(404, {"error": "not found"})

        def do_POST(self):
            url = urlparse(self.path)
            if not self._allowed(url):
                return self._send(403, {"error": "forbidden"})
            length = int(self.headers.get("Content-Length") or 0)
            if length > skins.MAX_SKIN + 1024:
                return self._send(413, {"error": "too big"})
            raw = self.rfile.read(length)
            if url.path == "/api/skins/import":          # the body is the .wsz / .wmz itself
                try:
                    return self._send(200, skins.import_bytes(raw, unquote(self.headers.get("X-Name", "skin.wsz"))))
                except skins.SkinError as e:
                    return self._send(400, {"error": str(e)})
            try:
                body = json.loads(raw or b"{}")
            except ValueError:
                return self._send(400, {"error": "bad json"})
            if url.path in ("/api/skins/search", "/api/skins/files", "/api/skins/get", "/api/skins/remove"):
                try:
                    if url.path.endswith("search"):
                        return self._send(200, skins.search(str(body.get("q", "")), int(body.get("page", 1)),
                                                            kind="wmp" if body.get("kind") == "wmp" else "winamp"))
                    if url.path.endswith("files"):
                        return self._send(200, skins.files(str(body.get("identifier", ""))))
                    if url.path.endswith("get"):
                        return self._send(200, skins.fetch(str(body.get("identifier", "")), str(body.get("file") or "") or None))
                    skins.remove(str(body.get("id", "")))
                    return self._send(200, {"ok": True})
                except skins.SkinError as e:
                    return self._send(400, {"error": str(e)})
                except (OSError, ValueError, KeyError) as e:
                    return self._send(502, {"error": f"the Internet Archive didn't answer ({e})"})
            if url.path == "/api/run":
                args = body.get("args")
                if not (isinstance(args, list) and args and all(isinstance(x, str) for x in args)
                        and args[0] in COMMANDS):
                    return self._send(400, {"error": "not a mixarchive command"})
                if not job.start(args):
                    return self._send(409, {"error": "another command is still running"})
                return self._send(200, job.state())
            if url.path == "/api/stop":
                job.stop()
                return self._send(200, job.state(len(job.lines)))
            if url.path == "/api/updates/check":     # About > Check for updates: ask PyPI now
                return self._send(200, about(updates.check(force=True)))
            if url.path == "/api/updates/daily":     # About's switch for the daily check
                if not isinstance(body.get("on"), bool):
                    return self._send(400, {"error": "on: true or false"})
                save_setting("check_updates", body["on"])
                return self._send(200, about())
            if url.path == "/api/settings":      # first run: where the music goes
                root = body.get("library_root")
                if library() or not isinstance(root, str) or not os.path.isabs(root.strip()):
                    return self._send(400, {"error": "a full folder path, before the first collection"})
                if os.path.isfile(root.strip()):
                    return self._send(400, {"error": "that's a file, not a folder"})
                save_setting("library_root", os.path.normpath(root.strip()))
                return self._send(200, {"library_root": library_root()})
            if url.path == "/api/open":
                try:
                    if body.get("what") == "rekordbox":
                        open_rekordbox()
                    elif body.get("what") == "folder" and body.get("name") in library():
                        open_folder(library()[body["name"]])
                    elif body.get("what") == "place" and isinstance(body.get("id"), str):
                        folder = places.path_of(body["id"])      # only a place the map lists
                        if not folder or not os.path.isdir(folder):
                            return self._send(400, {"error": "that folder isn't there"})
                        open_folder(folder)
                    else:
                        return self._send(400, {"error": "can't open that"})
                except Exception as e:
                    return self._send(500, {"error": str(e)})
                return self._send(200, {"ok": True})
            self._send(404, {"error": "not found"})

    class Server(ThreadingHTTPServer):
        # on Windows SO_REUSEADDR lets a second GUI bind a port the first still listens on,
        # and requests then reach the first one (which rejects the new token)
        allow_reuse_address = os.name != "nt"

    for p in range(port, port + 20):
        try:
            server = Server(("127.0.0.1", p), Handler)
            port = p
            break
        except OSError:
            continue
    else:
        raise SystemExit(f"no free port between {port} and {port + 19}")
    return server, f"http://127.0.0.1:{port}/?t={token}", job


def page_path(page):
    """"radio", "/radio" or "classic" -> its path in PAGES. Only the last part counts, so a
    path Git Bash rewrote ("/radio" -> "C:/Program Files/Git/radio") still works."""
    name = page.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower() or "classic"
    if name not in PAGE_NAMES:
        raise SystemExit(f"no such page: {page} (one of {', '.join(PAGE_NAMES)})")
    return PAGE_NAMES[name]


def stop_job_on_signals(job):
    """macOS / Linux: the job runs in a session of its own (so Stop can end its whole group),
    which a closed Terminal (SIGHUP) or a kill (SIGTERM) doesn't reach; end it with us."""
    if os.name == "nt":
        return

    def handler(signum, frame):
        job.stop()
        raise SystemExit(128 + signum)

    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, handler)


def serve(port=8765, open_browser=True, page=DEFAULT_PAGE):
    """`mixarchive gui`: the GUI in the browser."""
    page = page_path(page)
    server, address, job = make_server(port)
    stop_job_on_signals(job)
    address = address.replace("/?t=", f"{page}?t=", 1)
    daily_update_check()
    print(f"mixarchive GUI: {address}\n(keep this window open while you use it; Ctrl+C stops it)", flush=True)
    if open_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        job.stop()


def window(port=8765, page=DEFAULT_PAGE):
    """`mixarchive app`: the same GUI in a window of its own (pywebview: WebView2 on Windows,
    WebKit on macOS). Closing the window stops the server; while a command runs it stays open
    and the page says why (Stop first), so a long fetch doesn't die from a stray click.
    page: which design to open on (see page_path)."""
    page = page_path(page)      # before anything starts
    try:
        import webview
    except ImportError:
        raise SystemExit(f"The window needs pywebview, which comes with mixarchive; put it back with: "
                         f"{reinstall_hint()}\n(Meanwhile `mixarchive gui` opens it in the browser.)")

    server, address, job = make_server(port)
    stop_job_on_signals(job)
    address = address.replace("/?t=", f"{page}?t=", 1)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    daily_update_check()
    print(f"mixarchive app: {address}", flush=True)
    win = webview.create_window("mixarchive", address, width=1280, height=880, min_size=(860, 600))

    def closing():
        if job.running:
            job.close_asked = time.time()
            return False
        return True

    win.events.closing += closing
    try:
        # private_mode off keeps localStorage (the skin) between runs
        webview.start(private_mode=False, storage_path=os.path.join(APP_DIR, "cache", "webview"))
    finally:
        job.stop()
        server.shutdown()
