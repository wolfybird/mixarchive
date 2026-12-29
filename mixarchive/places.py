"""Where mixarchive's things live, for the GUI's map: its own data folder, where new collections
go, each collection with its originals and split folders, rekordbox's database and the copies
mixarchive keeps of it, the backups settings.json names, the stick backup and its snapshots,
and the rekordbox sticks plugged in now; with each drive's name, size and free space. Paths
and existence only, so it stays quick (the collections' sizes come from gui.collection_info)."""
import os
import shutil
import sys

from .collection import Collection, library, library_root
from .rbmonitor import find_sticks, volume_info
from .split import FORMATS
from .util import APP_DIR, settings


def rekordbox_dir():
    """Where rekordbox keeps its database (master.db) and settings."""
    if os.name == "nt":
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming"), "Pioneer", "rekordbox")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Pioneer/rekordbox")
    return ""


def drive_of(path):
    """"S:" on Windows; elsewhere the mount point the path is on."""
    path = os.path.abspath(path)
    if os.name == "nt":
        return os.path.splitdrive(path)[0].upper()
    while not os.path.ismount(path):
        up = os.path.dirname(path)
        if up == path:
            break
        path = up
    return path


def rb_backups_dir(root=None):
    """The copies of rekordbox's database that rbsync, files and merge make before writing."""
    root = root or library_root()
    return os.path.join(os.path.dirname(root), "_rekordbox backups") if root else ""


def place_list(sticks=()):
    """[{id, kind, name, path, exists, drive, ...}]: every place mixarchive knows, plus the sticks
    given (their roots). Touches only the places' own folders."""
    s = settings()
    out = []

    def add(pid, kind, name, path, **extra):
        # paths from settings.json may be anything: text only, "~" and relative ones as settings() reads them
        if not isinstance(path, str) or not path.strip():
            return
        path = os.path.normpath(os.path.join(APP_DIR, os.path.expanduser(path.strip())))
        out.append({"id": pid, "kind": kind, "name": name, "path": path, "exists": os.path.exists(path),
                    "drive": drive_of(path), **extra})

    add("data", "mixarchive", "mixarchive's own files", APP_DIR,
        items=[f for f in ("settings.json", "library.json", "cache", "skins", "tools")
               if os.path.exists(os.path.join(APP_DIR, f))])
    root = library_root()
    add("library", "library", "New collections go here", root)
    for name, croot in library().items():
        try:
            c = Collection(croot)
            outputs = [{"format": FORMATS[f][0], "path": os.path.join(c.out_root, FORMATS[f][0]),
                        "exists": os.path.isdir(os.path.join(c.out_root, FORMATS[f][0])), "rekordbox": f == "mp3"}
                       for f in c.config.get("formats") or ["mp3"] if f in FORMATS]
            add("collection:" + name, "collection", name, croot, originals=os.path.normpath(c.originals), outputs=outputs)
        except Exception as e:        # a half-made collection still shows where it is
            add("collection:" + name, "collection", name, croot, error=str(e))
    add("rekordbox", "rekordbox", "rekordbox's database", rekordbox_dir())
    add("rb-backups", "rb-backups", "Copies of rekordbox's database, made before each write", rb_backups_dir(root))
    for i, b in enumerate(s.get("backups") or []):
        if isinstance(b, dict):
            src = b.get("from")
            add(f"backup:{i}", "backup", str(b.get("name") or "Backup"), b.get("to"), source=src if isinstance(src, str) else "")
    add("usb-mirror", "stick-backup", "Backup of the USB stick", s.get("usb_mirror"))
    add("snapshots", "snapshots", "Snapshots of the sticks", s.get("stick_snapshots"))
    for r in sticks:
        add("stick:" + drive_of(r), "stick", "rekordbox export (for the players)", r,
            label=volume_info(r)[0] if os.name == "nt" else "")
    return out


def places(sticks=None):
    """{"places": place_list(), "drives": [{drive, label, total, free}]}, with the sticks plugged in
    now (sticks: their roots, to skip looking). Looks at every drive: only for the map itself."""
    out = place_list(find_sticks() if sticks is None else sticks)
    drives = {}
    for p in out:
        d = p["drive"]
        if not d or d in drives:
            continue
        top = d + "\\" if os.name == "nt" else d
        try:
            use = shutil.disk_usage(top)
        except OSError:               # not plugged in, say
            use = None
        drives[d] = {"drive": d, "label": (volume_info(top)[0] if os.name == "nt" else os.path.basename(d) or d),
                     "total": use.total if use else None, "free": use.free if use else None}
    return {"places": out, "drives": list(drives.values())}


def path_of(pid):
    """The folder a place id names (for "open it"), or None: only places the map lists. A stick's
    id names its drive, which must still hold a rekordbox export; no other drive is touched."""
    if pid.startswith("stick:"):
        root = pid[len("stick:"):] + ("\\" if os.name == "nt" else "")
        return root if os.path.isfile(os.path.join(root, "PIONEER", "rekordbox", "export.pdb")) else None
    return next((p["path"] for p in place_list() if p["id"] == pid), None)
