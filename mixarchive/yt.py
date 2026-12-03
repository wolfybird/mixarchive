"""yt-dlp wrappers. Uses the Windows cert store (no-certifi) and UTF-8 output."""
import glob
import os
import re
import shutil
import subprocess
import time

from .util import APP_DIR, EXE, settings

# YouTube's answer when it distrusts the connection (or the signed-in account), and its rate
# limit: every video request then fails until it lifts, so a run stops at the first one. Retrying
# other videos or other clients only adds requests while YouTube is watching.
BOT_CHECK = re.compile(r"confirm (?:that )?you(?:.?re| are) not a bot|content isn.?t available, try again later", re.I)
BROWSERS = ("firefox", "brave", "chrome", "chromium", "edge", "opera", "safari", "vivaldi", "whale")
TEST_VIDEO = "jNQXAC9IVRw"        # "Me at the zoo": public since 2005, for `youtube --test`
# yt-dlp's `-t sleep`: from `slow_from` videos in a batch on (settings.json), a long run stays
# under YouTube's limits; smaller batches keep the quick pace
QUICK = ["--sleep-requests", "0.5", "--sleep-interval", "1", "--max-sleep-interval", "4"]
SLOW = ["--sleep-requests", "0.75", "--sleep-interval", "10", "--max-sleep-interval", "20"]
SLOW_BETWEEN_MIXES = (10, 20)     # seconds, at random, before each mix of a slow run


class Blocked(Exception):
    """YouTube's bot check (or rate limit). Not a RuntimeError on purpose: code that skips one
    unavailable video and carries on must not take this for that video being gone."""


def sign_in(s=None):
    """yt-dlp's cookie options for the spare account (`mixarchive youtube`), or []."""
    s = s or settings()
    if s.get("youtube_cookies_browser"):
        return ["--cookies-from-browser", s["youtube_cookies_browser"]]
    if s.get("youtube_cookies_file"):
        return ["--cookies", s["youtube_cookies_file"]]
    return []


def signed_in_as(s=None):
    """How yt-dlp signs in, in words ("" when it doesn't)."""
    s = s or settings()
    if s.get("youtube_cookies_browser"):
        browser, _, profile = s["youtube_cookies_browser"].partition(":")
        browser = browser.split("+")[0]
        if browser == "firefox" and os.path.isabs(profile):   # its folder: <random>.<name>
            profile = os.path.basename(profile.rstrip("\\/")).split(".", 1)[-1]
        return f"{browser.capitalize()} profile {profile}"
    if s.get("youtube_cookies_file"):
        return f"cookies file {s['youtube_cookies_file']}"
    return ""


def firefox_profiles():
    """{profile name: its folder} from Firefox's profiles.ini (what about:profiles lists)."""
    import configparser
    roots = ([os.path.expandvars(r"%APPDATA%\Mozilla\Firefox")] if os.name == "nt" else
             [os.path.expanduser("~/Library/Application Support/Firefox"),
              os.path.expanduser("~/.config/mozilla/firefox"), os.path.expanduser("~/.mozilla/firefox")])
    found = {}
    for root in roots:
        ini = configparser.RawConfigParser()
        try:
            ini.read(os.path.join(root, "profiles.ini"), encoding="utf-8")
        except (configparser.Error, UnicodeDecodeError):
            continue
        for sec in ini.sections():
            if sec.startswith("Profile") and ini.has_option(sec, "Name") and ini.has_option(sec, "Path"):
                path = ini.get(sec, "Path")
                if ini.get(sec, "IsRelative", fallback="1") == "1":
                    path = os.path.join(root, *path.split("/"))
                found.setdefault(ini.get(sec, "Name"), os.path.normpath(path))
    return found


def browser_spec(spec):
    """Check `--browser BROWSER:PROFILE` and turn a Firefox profile's name into its folder (yt-dlp
    wants the folder). A browser with no profile is refused: yt-dlp would read its newest or
    default profile, most likely the main account's. Raises ValueError with what to do."""
    head, _, profile = spec.strip().partition(":")
    browser = head.split("+")[0].lower()
    if browser not in BROWSERS:
        raise ValueError(f"{browser or spec!r} isn't a browser yt-dlp reads cookies from ({', '.join(BROWSERS)})")
    if not profile:
        raise ValueError(f"name the profile the spare account is signed in to, e.g. {browser}:youtube. On its own "
                         f"yt-dlp would read {browser}'s newest or default profile: most likely your main account")
    if browser == "firefox":
        name, sep, container = profile.partition("::")
        if not os.path.isabs(name):
            profiles = firefox_profiles()
            match = profiles.get(name) or next((p for n, p in profiles.items() if n.lower() == name.lower()), None)
            if not match:
                raise ValueError(f"Firefox has no profile called {name!r} (it has: {', '.join(profiles) or 'none'}). "
                                 f"Make one in about:profiles and sign in to YouTube there with the spare account")
            name = match
        if not os.path.isdir(name):
            raise ValueError(f"{name} isn't there: is that Firefox profile still around?")
        profile = name + sep + container
    return f"{head.lower()}:{profile}"


SPARE_ACCOUNT = """\
  Sign yt-dlp in with a SPARE YouTube account, never your main one: YouTube can flag or close an
  account that's used this way. Any free account works; no YouTube Premium needed.
    1. In Firefox, open about:profiles and Create a New Profile (e.g. youtube). Launch it and sign
       in to YouTube there with the spare account. Use that profile only for this.
    2. mixarchive youtube --browser firefox:youtube
    3. mixarchive youtube --test     (one request, to see whether YouTube lets it in)
  Or a cookies.txt file: mixarchive youtube --cookies FILE. Stop signing in: --off.
  In the app: Add sources > YouTube sign-in."""


def help_sign_in(signed_in=""):
    """What to do when YouTube asks for the bot check: shown by the CLI and the app."""
    if signed_in:
        return (f"   It's asking the signed-in spare account too ({signed_in}). Leave it a few hours, or a day,\n"
                f"   before fetching again: each try while it asks keeps the check on.\n"
                f"   `mixarchive youtube --test` makes one request to see whether it has lifted.")
    return ("   mixarchive stopped instead of retrying: each request while YouTube asks keeps the check on.\n"
            "  - Wait: the check usually lifts by itself, often within hours to a few days.\n"
            "  - Or:\n" + SPARE_ACCOUNT)


def error_line(text):
    """yt-dlp's last ERROR line, without the "ERROR: [youtube] <id>: " part (or the text's tail)."""
    lines = [ln for ln in (text or "").splitlines() if ln.startswith("ERROR:")]
    if not lines:
        return (text or "").strip()[-300:]
    return re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)?([\w-]{11}:\s*)?", "", lines[-1]).strip()

# Opus 251 is full-band (~20 kHz); AAC 140 is low-passed at ~16 kHz.
AUDIO_FORMAT = "251/140/bestaudio"
# Some uploads (all of DFA's) answer 403 on every direct stream unless the request
# carries a GVS PO token. The bgutil provider (tools/bgutil-ytdlp-pot-provider, run as a
# localhost server) mints them for the mweb client, which then gets Opus 251. The HLS
# copy of AAC 140 is the last resort: same audio as 140, 16 kHz low-pass.
POT_CLIENT = "mweb"
HLS_FORMAT = "234/233"
POT_HOME = os.path.join(APP_DIR,
                        "tools", "bgutil-ytdlp-pot-provider", "server")
POT_URL = "http://127.0.0.1:4416/ping"
_pot_proc = None


def pot_server():
    """Make sure the PO token provider is answering on localhost:4416 (start it if
    installed and not running; it stops when mixarchive exits). Returns True if up."""
    global _pot_proc
    import atexit
    import urllib.request

    def up():
        try:
            with urllib.request.urlopen(POT_URL, timeout=2):
                return True
        except OSError:
            return False

    if up():
        return True
    modules = os.path.join(POT_HOME, "node_modules")
    if _pot_proc or not os.path.isdir(modules):
        return False
    beside = os.path.join(os.path.dirname(settings()["ytdlp"]), "deno" + EXE)
    deno = beside if os.path.isfile(beside) else shutil.which("deno")
    if not deno:
        return False
    # --allow-sys=ca + DENO_TLS_CA_STORE: the provider's HTTP client (axios) uses the Windows
    # certificate store, so a TLS-inspecting proxy whose root CA is only there still works
    _pot_proc = subprocess.Popen(
        [deno, "run", "--allow-env", "--allow-net", "--allow-ffi=.", "--allow-read=.",
         "--allow-sys=ca", os.path.join("..", "src", "main.ts")],
        cwd=modules, env=dict(os.environ, DENO_TLS_CA_STORE="system"),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    atexit.register(_pot_proc.terminate)
    for _ in range(30):
        if up():
            return True
        time.sleep(1)
    return False


def ffmpeg_location(s):
    """yt-dlp's --ffmpeg-location: ffmpeg's folder, unless it's the ffmpeg on PATH (then yt-dlp
    finds ffmpeg and ffprobe there itself, even when they're in different folders)."""
    d, on_path = os.path.dirname(s["ffmpeg"]), shutil.which("ffmpeg")
    if not d or (on_path and os.path.normcase(on_path) == os.path.normcase(s["ffmpeg"])):
        return []
    return ["--ffmpeg-location", d]


def _run(args, check=False, log=None, total=None):
    """log: a file path to stream yt-dlp's output to (long batch runs); with total, an
    "  i/total singles" line goes to stdout as each video starts, counting the ones before
    it as done (the GUI's progress bar), and total/total at the end. YouTube's bot check
    raises Blocked (a batch is stopped at the first one)."""
    s = settings()
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if os.path.dirname(s["ytdlp"]):      # deno sits beside it; never an empty entry (= cwd)
        env["PATH"] = os.path.dirname(s["ytdlp"]) + os.pathsep + env.get("PATH", "")
    cmd = [s["ytdlp"], "--compat-options", "no-certifi", *sign_in(s)] + args
    if log:
        blocked = None
        with open(log, "a", encoding="utf-8") as fh, subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, stdin=subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="replace") as p:
            try:
                started = 0
                for line in p.stdout:
                    fh.write(line)
                    if BOT_CHECK.search(line):    # the rest of the batch would get the same answer
                        blocked = error_line(line)
                        p.kill()
                        break
                    if total and "Extracting URL" in line:   # one per video in the batch file
                        print(f"    {min(started, total)}/{total} singles", flush=True)
                        started += 1
                p.wait()
            except BaseException:     # a full disk, Ctrl+C: don't leave yt-dlp downloading on
                p.kill()
                raise
        if blocked:
            raise Blocked(blocked)
        if total:
            print(f"    {total}/{total} singles", flush=True)
        return p
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env)
    if BOT_CHECK.search(r.stderr or ""):
        raise Blocked(error_line(r.stderr))
    if check and r.returncode:
        raise RuntimeError(f"yt-dlp failed ({r.returncode}): {error_line(r.stderr)}")
    return r


def _rows(out, keys):
    rows = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) != len(keys):
            continue
        row = dict(zip(keys, parts))
        try:
            row["duration"] = float(row["duration"])
        except (KeyError, ValueError):
            row["duration"] = None
        rows.append(row)
    return rows


def search(query, n=8):
    r = _run(["--flat-playlist", "--print",
              "%(id)s\t%(duration)s\t%(channel)s\t%(title)s", f"ytsearch{n}:{query}"])
    return _rows(r.stdout, ["id", "duration", "channel", "title"])


def playlist(url):
    r = _run(["--flat-playlist", "--print",
              "%(playlist_index)s\t%(id)s\t%(duration)s\t%(title)s", url], check=True)
    return _rows(r.stdout, ["index", "id", "duration", "title"])


def videos(ids):
    """[{index, id, duration, channel, title}] for single videos, in order. Unavailable
    ones come back with duration None (resolve skips them)."""
    r = _run(["--ignore-errors", "--print", "%(id)s\t%(duration)s\t%(channel)s\t%(title)s", "--", *ids])
    got = {row["id"]: row for row in _rows(r.stdout, ["id", "duration", "channel", "title"])}
    return [{**(got.get(v) or {"id": v, "duration": None, "channel": "", "title": "[Unavailable video]"}),
             "index": n} for n, v in enumerate(ids, 1)]


def list_title(url):
    """A channel's name ('Mood Hut') or a playlist's title, from its first entry."""
    r = _run(["--flat-playlist", "--playlist-items", "1", "--print",
              "%(playlist_title)s\t%(playlist_channel)s", url], check=True)
    title, _, channel = (r.stdout.strip().splitlines() or [""])[0].partition("\t")
    if kind_of(url)[0] == "channel" and channel not in ("", "NA"):
        return channel
    return re.sub(r" - (Videos|Home)$", "", title) if title != "NA" else ""


VIDEO = re.compile(r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|live/|embed/))([\w-]{11})")
CHANNEL = re.compile(r"^(https?://(?:www\.|m\.)?youtube\.com/(?:@[^/?#]+|channel/[\w-]+|c/[^/?#]+|user/[^/?#]+))"
                     r"(/[a-z]*)?/?(?:[?#].*)?$")


def kind_of(url):
    """('video', id) | ('playlist', url) | ('channel', its /videos page) | (None, url).
    A watch link that is also in a playlist (&list=) counts as the video."""
    u = url.strip()
    if re.fullmatch(r"[\w-]{11}", u):
        return "video", u
    m = VIDEO.search(u)
    if m:
        return "video", m.group(1)
    if re.search(r"youtube\.com/playlist\?(?:.*&)?list=[\w-]+", u):
        return "playlist", "https://www.youtube.com/playlist?list=" + re.search(r"list=([\w-]+)", u).group(1)
    m = CHANNEL.match(u)
    if m:
        tab = m.group(2) if m.group(2) in ("/videos", "/streams") else "/videos"
        return "channel", m.group(1) + tab
    return None, u


def fetch_info(video_id, dest_dir, comments=True):
    """Write <dest_dir>/<id>.info.json (with top comments) and return its path."""
    os.makedirs(dest_dir, exist_ok=True)
    args = ["--skip-download", "--write-info-json", "-o",
            os.path.join(dest_dir, "%(id)s.%(ext)s")]
    if comments:
        args += ["--write-comments", "--extractor-args",
                 "youtube:max_comments=150,all,0;comment_sort=top"]
    _run(args + ["--", video_id], check=True)
    return os.path.join(dest_dir, f"{video_id}.info.json")


def download_audio(video_id, dest_noext, attempts=4):
    """Best original audio stream, remuxed without re-encoding (.opus or .m4a),
    with the thumbnail embedded. Returns the written path. YouTube intermittently
    answers 403 for a stream URL; a fresh try with the default client usually works
    (other clients often lack formats without PO tokens), so `tv` is the last resort.
    YouTube's bot check isn't retried: it raises Blocked at once."""
    s = settings()
    clients = [None, POT_CLIENT, None, "tv"]
    for i in range(attempts + 1):
        hls = i == attempts                     # last resort: the HLS copy of AAC 140
        client = None if hls else clients[i % len(clients)]
        if client == POT_CLIENT and not pot_server():
            client = None
        args = ["-f", HLS_FORMAT if hls else AUDIO_FORMAT, "-x", "--embed-thumbnail",
                "--convert-thumbnails", "jpg", *ffmpeg_location(s),
                "-o", dest_noext + ".%(ext)s"]
        if client:
            args += ["--extractor-args", f"youtube:player_client={client}"]
        r = _run(args + ["--", video_id])
        if r.returncode == 0:
            break
        if hls:
            raise RuntimeError(f"yt-dlp failed after {attempts + 1} tries: {r.stderr.strip()[-300:]}")
        time.sleep(5 * (i + 1))
    hits = [p for p in glob.glob(glob.escape(dest_noext) + ".*")
            if p.lower().endswith((".opus", ".m4a", ".mp3", ".ogg", ".webm"))]
    if not hits:
        raise RuntimeError(f"no audio written for {video_id}")
    return hits[0]


def slow(n, s=None):
    """Whether a batch of n videos gets the slow pace (settings.json's slow_from; 0 = never)."""
    first = int((s or settings()).get("slow_from") or 0)
    return bool(first) and n >= first


def download_batch(video_ids, dest_dir, info_dir, log, fmt=AUDIO_FORMAT, client=None, slow_pace=None):
    """Many single-track videos in one yt-dlp session: best original audio (no
    re-encode, thumbnail embedded) as <dest>/<title> [<id>].<ext>, plus
    <info_dir>/<id>.info.json. Unavailable videos are skipped (re-run to retry);
    the sleeps keep a long run under YouTube's rate limits (slow_pace: the long sleeps,
    by default from settings.json's slow_from videos on). YouTube's bot check stops
    the batch (Blocked)."""
    s = settings()
    if slow_pace is None:
        slow_pace = slow(len(video_ids), s)
    os.makedirs(dest_dir, exist_ok=True)
    todo = os.path.join(info_dir, "_batch.txt")
    os.makedirs(info_dir, exist_ok=True)
    with open(todo, "w", encoding="utf-8") as fh:
        fh.write("\n".join(video_ids) + "\n")
    args = ["-f", fmt, "-x", "--embed-thumbnail", "--convert-thumbnails", "jpg", *ffmpeg_location(s),
            "--write-info-json", "--no-write-comments", "--no-overwrites", "--ignore-errors",
            "--retries", "10", "--extractor-retries", "5", "--newline", "--no-progress",
            *(SLOW if slow_pace else QUICK),
            "-o", os.path.join(dest_dir, "%(title).120B [%(id)s].%(ext)s"),
            "-o", "infojson:" + os.path.join(info_dir, "%(id)s"),
            "-a", todo]
    if client:
        args += ["--extractor-args", f"youtube:player_client={client}"]
    return _run(args, log=log, total=len(video_ids)).returncode


def test_sign_in():
    """One request for a public video, signed in as set up: (True, its title) or (False, why)."""
    try:
        r = _run(["--no-warnings", "--print", "%(title)s", "--", TEST_VIDEO])
    except Blocked as e:
        return False, f"YouTube still asks to confirm it's not a bot ({str(e)[:90]})"
    if r.returncode:
        return False, error_line(r.stderr)
    return True, r.stdout.strip()


def stream_url(video_id, fmt="bv*[height<=720][vcodec^=avc1]"):
    r = _run(["-g", "-f", fmt, "--", video_id], check=True)
    return r.stdout.strip().splitlines()[0]
