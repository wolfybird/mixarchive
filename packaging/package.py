"""Packs the built app for download, into dist/, and prints the file's path:

- Windows: mixarchive-VERSION-windows.zip, the mixarchive folder with a README.txt
- macOS: mixarchive-VERSION-macos-apple-silicon.dmg (or -intel), the app, a link to
  Applications and a "Read me first.txt"

Each also has LICENSE and THIRD-PARTY-NOTICES.txt. After PyInstaller, from the repository
root: python packaging/package.py
"""
import os
import platform
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DIST = os.path.join(ROOT, "dist")
NOTICES = os.path.join(HERE, "build", "THIRD-PARTY-NOTICES.txt")
RELEASES = "https://github.com/wolfybird/mixarchive/releases"

WINDOWS_README = """\
mixarchive {version} for Windows
{rule}

Start it: double-click mixarchive.exe. Keep this folder together; the program needs the
_internal folder beside it. You can put the folder anywhere, for example in Documents, and
make a shortcut to mixarchive.exe (right-click > Send to > Desktop).

The first time, Windows may say "Windows protected your PC": mixarchive isn't signed with a
paid certificate. Click "More info", then "Run anyway".

Everything it needs is inside: Python, yt-dlp, ffmpeg and deno. Nothing else to install.

Your settings and the list of your collections are kept in %APPDATA%\\mixarchive; your music
goes in the music folder you pick (Music\\mixarchive in your home folder unless you choose
another).

Updating: download the new zip from
{releases}
and replace this folder with the new one. Your settings and your music aren't in this
folder, so they stay as they are.

Command line: mixarchive-cli.exe is mixarchive's command line, for a terminal opened in
this folder: .\\mixarchive-cli --help

Guide: https://github.com/wolfybird/mixarchive/blob/main/docs/guide.html
"""

MAC_README = """\
mixarchive {version} for macOS ({chip})
{rule}

Drag mixarchive into Applications, then open it from there. It needs macOS 14 (Sonoma) or
newer{chip_note}.

The first time, macOS won't open it: mixarchive isn't notarized by Apple (that needs a paid
developer account), so macOS can't check it.
- macOS 15 or newer: when it says "mixarchive" Not Opened, click Done. Open System Settings >
  Privacy & Security, scroll down to "mixarchive" was blocked, click Open Anyway, and confirm.
- macOS 14: right-click (or Control-click) mixarchive in Applications, choose Open, then Open.
- Or, in Terminal: xattr -dr com.apple.quarantine /Applications/mixarchive.app
After that it opens like any other app.

Everything it needs is inside: Python, yt-dlp, ffmpeg and deno. Nothing else to install.

Your settings and the list of your collections are kept in
~/Library/Application Support/mixarchive; your music goes in the music folder you pick
(Music/mixarchive in your home folder unless you choose another).

Updating: download the new disk image from
{releases}
and drag the new mixarchive into Applications, replacing the old one. Your settings and
your music stay as they are.

Command line: /Applications/mixarchive.app/Contents/MacOS/mixarchive --help

Guide: https://github.com/wolfybird/mixarchive/blob/main/docs/guide.html
"""


def version():
    sys.path.insert(0, ROOT)
    import mixarchive
    return mixarchive.__version__


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\r\n" if os.name == "nt" else "\n") as fh:
        fh.write(text)


def extras(folder):
    shutil.copy2(os.path.join(ROOT, "LICENSE"), os.path.join(folder, "LICENSE.txt"))
    shutil.copy2(NOTICES, os.path.join(folder, "THIRD-PARTY-NOTICES.txt"))


def windows(v):
    folder = os.path.join(DIST, "mixarchive")
    title = f"mixarchive {v} for Windows"
    write(os.path.join(folder, "README.txt"),
          WINDOWS_README.format(version=v, rule="=" * len(title), releases=RELEASES))
    extras(folder)
    base = os.path.join(DIST, f"mixarchive-{v}-windows")
    return shutil.make_archive(base, "zip", DIST, "mixarchive")


def mac(v):
    arm = platform.machine() == "arm64"
    chip, slug = ("Apple silicon", "apple-silicon") if arm else ("Intel", "intel")
    stage = os.path.join(DIST, "dmg")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    # ditto keeps the bundle exactly as built: its symlinks and its signature
    subprocess.run(["ditto", os.path.join(DIST, "mixarchive.app"), os.path.join(stage, "mixarchive.app")], check=True)
    os.symlink("/Applications", os.path.join(stage, "Applications"))
    title = f"mixarchive {v} for macOS ({chip})"
    note = "" if arm else ", on an Intel Mac (for Apple silicon, M1 and later, get the apple-silicon one)"
    write(os.path.join(stage, "Read me first.txt"),
          MAC_README.format(version=v, chip=chip, chip_note=note, rule="=" * len(title), releases=RELEASES))
    extras(stage)
    dmg = os.path.join(DIST, f"mixarchive-{v}-macos-{slug}.dmg")
    for attempt in range(5):     # hdiutil on CI machines sometimes finds the volume busy
        r = subprocess.run(["hdiutil", "create", "-volname", f"mixarchive {v}", "-srcfolder", stage,
                            "-fs", "HFS+", "-format", "UDZO", "-ov", dmg])
        if r.returncode == 0:
            return dmg
        time.sleep(10)
    raise SystemExit("hdiutil couldn't make the disk image")


if __name__ == "__main__":
    v = version()
    print(windows(v) if os.name == "nt" else mac(v))
