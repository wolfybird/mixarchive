"""Writes packaging/build/THIRD-PARTY-NOTICES.txt for the standalone app: everything in it
besides mixarchive, each with its licence, then the licence texts. The Python packages come
from the building Python's own records (mixarchive's dependencies; build tools left out),
so the list matches what the build bundles. Run with the Python that builds the app,
after `python -m pip install . pyinstaller`: python packaging/notices.py
"""
import importlib.metadata as md
import os
import re
import sys
import sysconfig

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "build", "THIRD-PARTY-NOTICES.txt")
# installed for the build, not bundled (PyInstaller's bootloader is, so it gets a section of its own)
BUILD_ONLY = {"mixarchive", "pyinstaller", "pyinstaller-hooks-contrib", "altgraph", "pefile", "macholib",
              "pywin32-ctypes", "pip", "setuptools", "wheel", "build", "pyproject-hooks"}
LICENCE_FILE = re.compile(r"^(licen[cs]e|copying|notice|authors)", re.I)

HEADER = """\
mixarchive {version} is free software under the GNU General Public License, version 3 or (at
your option) any later version: see LICENSE. Its source is at
https://github.com/wolfybird/mixarchive

This app also contains the programs and libraries below, each under its own licence. Their
licence texts follow the list.

Programs
--------
FFmpeg: ffmpeg and ffprobe, static builds under the GPL, version 3 or later (the same licence
  text as mixarchive's LICENSE). https://ffmpeg.org; each release's source is at
  https://ffmpeg.org/releases/. Built by gyan.dev on Windows (https://www.gyan.dev/ffmpeg/builds/)
  and by Martin Riedl on macOS (https://ffmpeg.martin-riedl.de), whose pages list each build's
  configuration and the libraries in it, with their sources.
Python {python} (Python Software Foundation License): https://www.python.org
PyInstaller's bootloader, which starts the app (GPL 2.0 with an exception that allows its use
  in any program): https://pyinstaller.org
The default skin, v2 Technics White Resting, a Winamp skin by johnnyg0: johnnyg0's artwork,
  not covered by mixarchive's licence.
  https://archive.org/details/winampskin_v2_technics_white_resting_by_johnnyg0

Python packages
---------------
"""


def licence(dist):
    meta = dist.metadata
    if meta.get("License-Expression"):
        return meta["License-Expression"]
    classifiers = [c.split(" :: ")[-1] for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
    if classifiers:
        return ", ".join(classifiers)
    text = (meta.get("License") or "").strip()
    if text and "\n" not in text and len(text) < 80:
        return text
    return "see its licence text below"


def homepage(dist):
    """Its home page or source, rather than whichever link it lists first (often a changelog)."""
    meta = dist.metadata
    urls = {}
    for entry in meta.get_all("Project-URL") or []:
        label, _, url = entry.partition(",")
        urls.setdefault(re.sub(r"[^a-z]", "", label.lower()), url.strip())
    if meta.get("Home-page"):
        return meta["Home-page"]
    for label in ("homepage", "home", "source", "sourcecode", "repository", "code", "github", "documentation"):
        if label in urls:
            return urls[label]
    return next(iter(urls.values()), "")


def licence_texts(dist):
    for f in dist.files or []:
        parts = str(f).replace("\\", "/").split("/")
        if parts[0].endswith(".dist-info") and (parts[1:2] == ["licenses"] or LICENCE_FILE.match(parts[-1])):
            try:
                with open(f.locate(), encoding="utf-8", errors="replace") as fh:
                    yield parts[-1], fh.read().strip()
            except OSError:
                pass


def python_licence():
    for d in (sys.base_prefix, sysconfig.get_path("stdlib")):
        path = os.path.join(d, "LICENSE.txt")
        if os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as fh:
                return fh.read().strip()
    return "https://docs.python.org/3/license.html"


def main():
    sys.path.insert(0, os.path.dirname(HERE))
    import mixarchive

    dists = {}
    for dist in md.distributions():
        name = re.sub(r"[-_.]+", "-", dist.metadata["Name"]).lower()
        if name not in BUILD_ONLY or name == "pyinstaller":
            dists.setdefault(name, dist)
    bundled = sorted(n for n in dists if n != "pyinstaller")

    out = [HEADER.format(version=mixarchive.__version__, python=sys.version.split()[0])]
    for name in bundled:
        d = dists[name]
        out.append(f"{d.metadata['Name']} {d.version} ({licence(d)}) {homepage(d)}".rstrip())
    out += ["", "", "Licence texts", "============="]
    out += ["", "---- Python", "", python_licence()]
    for name in bundled + ["pyinstaller"]:
        d = dists[name]
        for filename, text in licence_texts(d):
            out += ["", f"---- {d.metadata['Name']} {d.version}: {filename}", "", text]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(out) + "\n")
    print(f"{OUT}: {len(bundled)} packages")


if __name__ == "__main__":
    main()
