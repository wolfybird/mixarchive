"""Checks a standalone build from the inside. The built app runs it (it runs a .py file given
as its first argument), on CI after each build, or by hand from the repository root:

    dist\\mixarchive\\mixarchive-cli.exe packaging\\smoke_test.py            (Windows)
    dist/mixarchive.app/Contents/MacOS/mixarchive packaging/smoke_test.py   (macOS)

It works in a new, empty data folder (never your settings or collections) and contacts no one:
no YouTube, no rekordbox database.
"""
import glob
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import urllib.request

assert getattr(sys, "frozen", False), "run this with the built app, not with Python"
HOME = tempfile.mkdtemp(prefix="mixarchive-smoke-")
os.environ["MIXARCHIVE_HOME"] = HOME      # before mixarchive works out its data folder

from mixarchive import __version__, gui, util  # noqa: E402

# the app's own files: _internal on Windows; on macOS the app's Contents (its data files are in
# Contents/Resources, linked from Contents/Frameworks, which is sys._MEIPASS)
BUNDLE = os.path.normcase(os.path.realpath(
    os.path.dirname(sys._MEIPASS) if sys.platform == "darwin" else sys._MEIPASS))


def inside(path):
    return bool(path) and os.path.normcase(os.path.realpath(path)).startswith(BUNDLE)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       stdin=subprocess.DEVNULL)
    if r.returncode:
        raise AssertionError(f"{cmd} exited {r.returncode}:\n{r.stdout[-1500:]}\n{r.stderr[-3000:]}")
    return r


def check(name, ok, detail=""):
    if not ok:
        raise AssertionError(f"{name}: {detail}")
    print(f"ok  {name}" + (f": {detail}" if detail else ""), flush=True)


print(f"mixarchive {__version__}, {sys.executable}", flush=True)
check("standalone mode", util.FROZEN)
check("data folder", util.APP_DIR == HOME, util.APP_DIR)
s = util.settings()

for tool in ("ffmpeg", "ffprobe"):
    path = shutil.which(s[tool]) or s[tool]
    check(tool, inside(path), run([path, "-version"]).stdout.splitlines()[0])
util.require_ffmpeg()
deno = shutil.which("deno")
check("deno", inside(deno), run([deno, "--version"]).stdout.splitlines()[0])

py = util.console_python()
if os.name == "nt":
    check("console program", os.path.basename(py).lower() == "mixarchive-cli.exe", py)
    check("window program", os.path.isfile(os.path.join(os.path.dirname(py), "mixarchive.exe")))
out = run([py, "-I", "-u", "-m", "mixarchive", "--version"]).stdout.strip()
check("command line", out == f"mixarchive {__version__}", out)
run([py, "-I", "-m", "mixarchive", "list"])
done = threading.Event()
job = gui.Job(lambda args: done.set())      # as the window runs each command
job.start(["--version"])
done.wait(120)
check("a job from the window", job.code == 0 and f"mixarchive {__version__}" in job.lines, job.lines[-3:])

ytdlp = util.ytdlp_cmd(s)
check("yt-dlp command", ytdlp[1:] == ["-m", "yt_dlp"], ytdlp)
check("yt-dlp", True, run(ytdlp + ["--version"]).stdout.strip())
# no URL: it prints its setup, then stops for the missing URL
debug = subprocess.run(ytdlp + ["-v", "--ignore-config"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace").stderr
lines = {k: next((ln for ln in debug.splitlines() if k in ln), "") for k in ("exe versions", "JS runtimes")}
check("yt-dlp finds ffmpeg", "ffmpeg" in lines["exe versions"], lines["exe versions"])
check("yt-dlp finds deno", "deno" in lines["JS runtimes"], lines["JS runtimes"])
import yt_dlp_ejs  # noqa: E402
ejs = glob.glob(os.path.join(os.path.dirname(yt_dlp_ejs.__file__), "**", "*.js"), recursive=True)
check("yt-dlp-ejs scripts", bool(ejs), f"{len(ejs)} files")

import numpy, pyrekordbox, rekfix, sqlcipher3  # noqa: E401,E402,F401
from pyrekordbox.onelibrary.database import OneLibrary  # noqa: E402,F401
from rekfix import anlz, check as rekfix_check, names, pdb  # noqa: E402,F401
check("rekordbox libraries", util.has_pyrekordbox())
for script in ("rbfiles.py", "rbmerge.py", "rbmonitor.py"):     # rbmerge imports rbdb
    run([s["rbpython"], "-I", os.path.join(util.PKG_DIR, script), "--help"])
    check(script, True)
check("files via the command line", "usage: mixarchive files" in run([py, "-I", "-m", "mixarchive", "files", "--help"]).stdout)

import webview  # noqa: E402
if os.name == "nt":
    from webview.platforms import edgechromium, winforms  # noqa: F401
else:
    from webview.platforms import cocoa  # noqa: F401
check("window toolkit", True, f"pywebview {webview.__version__}" if hasattr(webview, "__version__") else "pywebview")

if sys.platform == "darwin":
    check("certificates", inside(os.environ.get("SSL_CERT_FILE")), os.environ.get("SSL_CERT_FILE", ""))
check("certificate store", ssl.create_default_context().cert_store_stats()["x509_ca"] > 0)

server, address, job = gui.make_server(8799)
threading.Thread(target=server.serve_forever, daemon=True).start()
for page in gui.PAGE_NAMES:
    url = address.replace("/?t=", gui.page_path(page) + "?t=", 1)
    check(f"page {page}", urllib.request.urlopen(url).status == 200)
server.shutdown()

shutil.rmtree(HOME, ignore_errors=True)
print("all ok", flush=True)
