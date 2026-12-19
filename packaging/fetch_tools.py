"""Gets what the standalone app brings besides Python, into packaging/build/tools:

- ffmpeg and ffprobe: the latest release, static builds for this platform, checked against
  the SHA-256 their builders publish. Windows: gyan.dev's essentials build; macOS: Martin
  Riedl's builds (Apple silicon or Intel, whichever this Mac is).
- deno, which yt-dlp needs for YouTube: the one pip installed with mixarchive's dependencies
  into this Python (run `python -m pip install .` first).

Run with the Python that builds the app: python packaging/fetch_tools.py
"""
import hashlib
import io
import os
import platform
import shutil
import stat
import sys
import sysconfig
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "build", "tools")
EXE = ".exe" if os.name == "nt" else ""


def get(url):
    """-> (the URL after redirects, the bytes)."""
    req = urllib.request.Request(url, headers={"User-Agent": "mixarchive-build"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return r.geturl(), r.read()


def verified(url):
    """A download checked against the .sha256 published beside it (beside the file a
    "latest" link redirects to, so both are the same build)."""
    final, data = get(url)
    want = get(final + ".sha256")[1].split()[0].decode().lower()
    got = hashlib.sha256(data).hexdigest()
    if got != want:
        raise SystemExit(f"{final}: SHA-256 is {got}, but {want} is published")
    print(f"{final}: {len(data) / 1e6:.0f} MB, SHA-256 matches")
    return data


def extract(data, names):
    """Each file in the zip whose last path part is in names -> OUT, executable."""
    found = set()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for member in z.namelist():
            name = member.rsplit("/", 1)[-1]
            if name in names:
                dest = os.path.join(OUT, name)
                with z.open(member) as src, open(dest, "wb") as fh:
                    shutil.copyfileobj(src, fh)
                os.chmod(dest, os.stat(dest).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
                found.add(name)
    missing = set(names) - found
    if missing:
        raise SystemExit(f"not in the download: {', '.join(sorted(missing))}")


def ffmpeg():
    if os.name == "nt":
        data = verified("https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip")
        extract(data, {"ffmpeg.exe", "ffprobe.exe"})
    elif sys.platform == "darwin":
        arch = {"arm64": "arm64", "x86_64": "amd64"}[platform.machine()]
        for tool in ("ffmpeg", "ffprobe"):
            data = verified(f"https://ffmpeg.martin-riedl.de/redirect/latest/macos/{arch}/release/{tool}.zip")
            extract(data, {tool})
    else:
        raise SystemExit("the standalone app is built for Windows and macOS only")


def deno():
    for d in (sysconfig.get_path("scripts"), os.path.dirname(sys.executable)):
        path = os.path.join(d, "deno" + EXE)
        if os.path.isfile(path):
            shutil.copy2(path, OUT)
            print(f"{path}: {os.path.getsize(path) / 1e6:.0f} MB")
            return
    raise SystemExit(f"deno not found next to {sys.executable}: run `{sys.executable} -m pip install .` first")


if __name__ == "__main__":
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    ffmpeg()
    deno()
