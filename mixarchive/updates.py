"""Is a newer mixarchive or yt-dlp out, and how to get it. PyPI is asked at most once a day (and
whenever the About panel's Check for updates is pressed); settings.json's check_updates turns
the daily check off. Updating runs pip in the environment each one lives in: yt-dlp when it's
mixarchive's own or a virtual environment's, mixarchive on pip and pipx installs. The standalone
app can't replace itself or the yt-dlp inside it, so it gets a link to the newest download instead."""
import importlib.util
import json
import os
import re
import shutil
import site
import subprocess
import sys
import sysconfig
import tempfile
import time
import urllib.request

from . import __version__
from .util import APP_DIR, EXE, FROZEN, NO_WINDOW, RELEASES, console_python, install_kind, load_json, \
    settings, ytdlp_cmd

CACHE = os.path.join(APP_DIR, "cache", "updates.json")
# Windows won't let pip replace a mixarchive that's running (its launcher .exe, its loaded
# libraries), so there it says what to run once mixarchive is closed, instead of trying
SELF_UPDATE = os.name != "nt"
DAY = 24 * 3600
PYPI = "https://pypi.org/pypi/{}/json"


def version_key(v):
    """2026.12.12 -> (2026, 12, 12); 0.3.10 sorts after 0.3.9, as text wouldn't."""
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def is_newer(latest, current):
    return bool(latest and current) and version_key(latest) > version_key(current)


def latest(name, timeout=6):
    """The newest release of a package on PyPI (stable releases only)."""
    req = urllib.request.Request(PYPI.format(name), headers={
        "User-Agent": f"mixarchive/{__version__} (update check)", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["info"]["version"]


def _ytdlp_in_user_site():
    """This Python's yt_dlp package is a pip install --user."""
    spec = importlib.util.find_spec("yt_dlp")
    return bool(spec and spec.submodule_search_locations and _user_site(list(spec.submodule_search_locations)[0]))


def _scripts_dirs():
    """Where pip puts this environment's programs: beside this Python, its scripts folder, and the
    user scripts folder when this Python's yt_dlp is a pip install --user (~/.local/bin is also every
    other Python's and pipx's, so a yt-dlp there is this one's only then)."""
    dirs = [os.path.dirname(sys.executable), sysconfig.get_path("scripts")]
    if site.ENABLE_USER_SITE and _ytdlp_in_user_site():
        try:
            dirs.append(sysconfig.get_path("scripts", sysconfig.get_preferred_scheme("user")))
        except (KeyError, ValueError):
            pass
    return {os.path.normcase(os.path.abspath(d)) for d in dirs if d}


def _own_ytdlp(s):
    """s["ytdlp"] is the yt-dlp that came with this mixarchive (same environment, or the app's)."""
    if FROZEN:
        return s["ytdlp"] == console_python()
    return os.path.normcase(os.path.dirname(os.path.abspath(s["ytdlp"]))) in _scripts_dirs()


def ytdlp_version(s=None):
    """The version of the yt-dlp mixarchive runs, or None. Read from the package's own file when
    it's this environment's (a running program keeps an imported module's old version), else
    asked of the program."""
    s = s or settings()
    if _own_ytdlp(s):
        spec = importlib.util.find_spec("yt_dlp")
        for d in (spec.submodule_search_locations or []) if spec else []:
            path = os.path.join(d, "version.py")
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as fh:
                    m = re.search(r"""__version__\s*=\s*['"]([^'"]+)""", fh.read())
                if m:
                    return m.group(1)
        if FROZEN:                     # inside the app's archive: it can't change while it runs
            try:
                from yt_dlp.version import __version__ as v
                return v
            except ImportError:
                return None
    try:
        r = subprocess.run([*ytdlp_cmd(s), "--version"], capture_output=True, text=True, timeout=60,
                           creationflags=NO_WINDOW)
        out = r.stdout.strip().splitlines()
        return out[0].strip() if r.returncode == 0 and out else None
    except (OSError, subprocess.SubprocessError):
        return None


def _user_site(module_dir):
    try:
        return os.path.normcase(os.path.abspath(module_dir)).startswith(os.path.normcase(site.getusersitepackages()))
    except Exception:
        return False


def ytdlp_update_cmd(s=None):
    """The command that updates the yt-dlp mixarchive runs, or None where this install can't:
    the app (its yt-dlp is built in), or a yt-dlp from outside this environment that isn't a
    virtual environment's (pip mustn't change a system's or a package manager's Python)."""
    s = s or settings()
    if FROZEN:
        return None
    if _own_ytdlp(s):
        py, user = console_python(), _ytdlp_in_user_site()
    else:                               # settings.json names it, or it's the one on PATH
        folder = os.path.dirname(os.path.abspath(s["ytdlp"]))
        py = os.path.join(folder, "python" + EXE)      # a venv's: <venv>/bin or <venv>\Scripts
        if not (os.path.isfile(py) and os.path.isfile(os.path.join(os.path.dirname(folder), "pyvenv.cfg"))):
            return None
        user = False
    return [py, "-m", "pip", "install", "--upgrade", *(["--user"] if user else []), "yt-dlp[default]"]


def mixarchive_update_cmd():
    """The command that updates mixarchive itself from here, or None: the app (a new download),
    a clone (its own copy of the code: git pull, or your edits), and Windows (see SELF_UPDATE)."""
    return _mixarchive_cmd() if SELF_UPDATE else None


def _mixarchive_cmd():
    kind = install_kind()
    if kind == "pipx":
        pipx = shutil.which("pipx")
        return [pipx, "upgrade", "mixarchive"] if pipx else None
    if kind == "pip":
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return [console_python(), "-m", "pip", "install", "--upgrade", *(["--user"] if _user_site(here) else []), "mixarchive"]
    return None


def check(force=False, s=None, network=True):
    """What's installed and what's out: {"mixarchive": {"current", "latest", "newer"},
    "ytdlp": {...}, "checked": time or None, "error": why PyPI didn't answer, or None,
    "enabled": the daily check, "install": install_kind()}. PyPI is asked when force, or
    when the daily check is on and the last answer is a day old (never with network=False);
    else the last answer counts."""
    s = s or settings()
    enabled = s.get("check_updates", True) is not False
    known = _read_cache()
    if force or (network and enabled and time.time() - (known.get("checked") or 0) > DAY):
        fresh = {"checked": time.time(), "error": None}
        for name, key in (("mixarchive", "mixarchive"), ("yt-dlp", "ytdlp")):
            try:
                fresh[key] = latest(name)
            except Exception as e:        # offline, PyPI down: say so in the panel, check again tomorrow
                fresh[key], fresh["error"] = known.get(key), f"PyPI didn't answer ({e})"
        _write_cache(fresh)
        known = fresh
    ytdlp = ytdlp_version(s)
    return {"mixarchive": {"current": __version__, "latest": known.get("mixarchive"),
                           "newer": is_newer(known.get("mixarchive"), __version__)},
            "ytdlp": {"current": ytdlp, "latest": known.get("ytdlp"), "newer": is_newer(known.get("ytdlp"), ytdlp)},
            "checked": known.get("checked"), "error": known.get("error"), "enabled": enabled,
            "install": install_kind()}


def _read_cache():
    """The last answer; a cache that's damaged or unreadable counts as none (asked again)."""
    try:
        known = load_json(CACHE, {})
    except (OSError, ValueError):
        return {}
    return known if isinstance(known, dict) else {}


def _write_cache(data):
    """Each writer its own temporary file, then a swap: two checks at once (the daily one and
    Check for updates, or an upgrade job) never mix their bytes; the last one wins."""
    try:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(CACHE), prefix="updates.", suffix=".tmp")
    except OSError:
        return
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        for _ in range(20):          # Windows refuses while a reader has the old one open
            try:
                return os.replace(tmp, CACHE)
            except PermissionError:
                time.sleep(0.1)
    except OSError:
        pass
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def how_to_update(state):
    """Plain words for what can't be done here, per package: {"mixarchive": str, "ytdlp": str}."""
    kind = state["install"]
    out = {}
    if state["mixarchive"]["newer"] and not mixarchive_update_cmd():
        cmd = _mixarchive_cmd() if kind in ("pip", "pipx") else None
        out["mixarchive"] = (f"download the new app: {RELEASES}" if kind == "app"
                             else "update the clone: git pull (or your own copy of the code)" if kind == "clone"
                             else f"close mixarchive, then run: {subprocess.list2cmdline(cmd)}" if cmd
                             else "close mixarchive, then run: pipx upgrade mixarchive")
    if state["ytdlp"]["newer"] and not ytdlp_update_cmd():
        out["ytdlp"] = (f"the app has yt-dlp built in: the newest app comes with a newer one ({RELEASES})"
                        if kind == "app" else f"update the yt-dlp mixarchive uses ({settings()['ytdlp']}) "
                        "the way it was installed")
    return out
