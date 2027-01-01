"""yt-dlp wrappers. Uses the Windows cert store (no-certifi) and UTF-8 output."""
import glob
import json
import os
import re
import shutil
import subprocess
import threading
import time

from .util import APP_DIR, EXE, save_json, settings, ytdlp_cmd

# yt-dlp's .info.json keeps every link YouTube offered: each stream's, each caption's. Those links
# are signed for the IP address that asked for them (an ip= parameter) and expire within hours, so
# they're of no use later and only give away where the download came from. The automatic captions
# alone are most of the file. mixarchive drops them all once yt-dlp has written the file (in a
# batch, as it moves on to the next video); the formats keep only what describes them (it reads
# format_id and abr).
INFO_DROP = ("automatic_captions", "subtitles", "requested_subtitles", "requested_formats",
             "requested_downloads", "url", "manifest_url", "fragment_base_url", "fragments",
             "http_headers", "cookies")
FORMAT_KEEP = ("format_id", "format_note", "ext", "acodec", "vcodec", "abr", "asr", "tbr",
               "audio_channels", "language", "filesize", "filesize_approx")
# ...and any other signed YouTube link, in a field a later yt-dlp may add
SIGNED_LINK = re.compile(r"^https?://[^/\s]*(?:googlevideo|youtube)\.com/\S*?[?&/]ip[=/]", re.I)

# YouTube's answer when it distrusts the connection (or the signed-in account), its rate limit and
# its captcha: every video request then fails until it lifts, so a run stops at the first one.
# Retrying other videos or other clients only adds requests while YouTube is watching.
BOT_CHECK = re.compile(r"confirm (?:that )?you(?:.?re| are) not a bot|content isn.?t available,? try again later"
                       r"|captcha challenge", re.I)
# yt-dlp couldn't read the sign-in's cookies (a browser profile that's gone, a moved cookies file):
# it fails every request the same way, so a run stops there too
COOKIES_FAILED = re.compile(r"cookies? database|cookies file|cookies\.sqlite|failed to load cookies|"
                            r"decrypt with DPAPI|containers\.json|firefox container|keyring|local state", re.I)
# ...one way it can: Firefox has the profile open, and Windows won't let yt-dlp copy its cookies.sqlite
LOCKED = re.compile(r"permission denied|used by another process", re.I)
# yt-dlp's own words when YouTube changed in a way this yt-dlp can't follow: a newer one usually
# can (its maintainers keep up within days), so mixarchive says how to update, once per run
OUTDATED = re.compile(r"yt-dlp -U|on the latest version|signature extraction failed|nsig extraction failed"
                      r"|unable to extract (?:player|yt ?initial|initial data)", re.I)
_said_outdated = False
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


class SignInFailed(Blocked):
    """yt-dlp can't read the cookies `mixarchive youtube` set up: every request would fail."""


def _refusal(line, signed_in):
    """The exception for a line of yt-dlp's output after which every request would fail the same
    way (Blocked, SignInFailed), or None. Only ERROR lines count: a title or a warning that says
    the words isn't YouTube refusing."""
    if not line.startswith("ERROR:"):
        return None
    if BOT_CHECK.search(line):
        return Blocked(error_line(line))
    if signed_in and COOKIES_FAILED.search(line):
        return SignInFailed(error_line(line))
    return None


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
        if browser == "firefox" and os.path.isabs(profile):   # its folder: <random>.<name when made>
            folder = os.path.normcase(os.path.normpath(profile.partition("::")[0]))
            profile = next((n for n, p in firefox_profiles().items() if os.path.normcase(p) == folder),
                           os.path.basename(folder).split(".", 1)[-1])     # renamed since: about:profiles' name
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
    1. In Firefox, open about:profiles and Create a New Profile (e.g. youtube). Launch it, sign in
       to YouTube there with the spare account, then close that window: while it's open, yt-dlp
       may not see the sign-in. Use that profile only for this.
    2. mixarchive youtube --browser firefox:youtube --test
       (one request to YouTube with it, then it's saved if yt-dlp can use it)
    3. Later, mixarchive youtube --test checks the saved sign-in again.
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


NOT_SET_UP = ("  No spare account is set up yet, so that request wasn't signed in. Set one up first: in the app,\n"
              "  pick its Firefox profile and press Use it, or `mixarchive youtube --browser firefox:NAME --test`.")


def cookies_hint(why):
    """What to do when yt-dlp can't read the sign-in's cookies (why: its error)."""
    if LOCKED.search(why):
        return ("Firefox seems to have that profile open, which can stop yt-dlp reading it: "
                "close its window, then try again.")
    return ("Is that Firefox profile (or cookies file) still there? Set it up again with `mixarchive youtube`, "
            "or stop signing in: `mixarchive youtube --off`.")


def error_line(text):
    """yt-dlp's last ERROR line, without the "ERROR: [youtube] <id>: " part (or the text's tail)."""
    lines = [ln for ln in (text or "").splitlines() if ln.startswith("ERROR:")]
    if not lines:
        return (text or "").strip()[-300:]
    return re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)?([\w-]{11}:\s*)?", "", lines[-1]).strip()


def reason(text):
    """yt-dlp's reason for a video, without the sign-in hint it adds to some (". Use --cookies...")."""
    return text.split(". Use --cookies")[0].strip()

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


def _maybe_outdated(line):
    """Say once per run, when yt-dlp's words suggest it, that a newer yt-dlp may fix it."""
    global _said_outdated
    if _said_outdated or not OUTDATED.search(line):
        return
    _said_outdated = True
    print("\n!! yt-dlp may be out of date: YouTube changes often, and a newer yt-dlp usually fixes errors like "
          "this one.\n   Update it: mixarchive upgrade --ytdlp (in the app: About > Check for updates)", flush=True)


def _run(args, check=False, log=None, total=None, s=None, on_video=None):
    """yt-dlp with args, signed in as s says (default: settings.json). log: a file path to stream
    yt-dlp's output to (long batch runs); with total, an "  i/total singles" line goes to stdout
    as each video starts, counting the ones before it as done (the GUI's progress bar), and
    total/total at the end; on_video(n) is called there too: yt-dlp is done with the batch's
    first n videos. Otherwise its output is returned (check: RuntimeError if it failed).
    Either way yt-dlp is stopped at the first line after which every request would fail
    (_refusal), so a batch or a list of videos never asks for the next one: YouTube's bot
    check raises Blocked, cookies it can't read SignInFailed."""
    s = s or settings()
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if os.path.dirname(s["ytdlp"]):      # deno sits beside it; never an empty entry (= cwd)
        env["PATH"] = os.path.dirname(s["ytdlp"]) + os.pathsep + env.get("PATH", "")
    signed_in = sign_in(s)
    cmd = [*ytdlp_cmd(s), "--compat-options", "no-certifi", *signed_in] + args
    pipes = dict(env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True, encoding="utf-8",
                 errors="replace")
    stop = None
    if log:
        with open(log, "a", encoding="utf-8") as fh, subprocess.Popen(cmd, stderr=subprocess.STDOUT, **pipes) as p:
            try:
                started = 0
                for line in p.stdout:
                    fh.write(line)
                    _maybe_outdated(line)
                    stop = _refusal(line, signed_in)
                    if stop:                  # the rest of the batch would get the same answer
                        p.kill()
                        break
                    if "Extracting URL" in line:     # one per video in the batch file
                        if on_video:
                            try:
                                on_video(started)
                            except Exception:     # a clean-up never stops the downloads
                                pass
                        if total:
                            print(f"    {min(started, total)}/{total} singles", flush=True)
                        started += 1
                p.wait()
            except BaseException:     # a full disk, Ctrl+C: don't leave yt-dlp downloading on
                p.kill()
                raise
        if stop:
            raise stop
        if total:
            print(f"    {total}/{total} singles", flush=True)
        return p
    out, err = [], []
    with subprocess.Popen(cmd, stderr=subprocess.PIPE, **pipes) as p:
        reader = threading.Thread(target=lambda: out.extend(p.stdout), daemon=True)
        reader.start()
        try:
            for line in p.stderr:     # its errors as they come: videos() asks for many in one call
                err.append(line)
                _maybe_outdated(line)
                stop = _refusal(line, signed_in)
                if stop:
                    p.kill()
                    break
            p.wait()
        except BaseException:
            p.kill()
            raise
        finally:
            reader.join()
    if stop:
        raise stop
    r = subprocess.CompletedProcess(cmd, p.returncode, "".join(out), "".join(err))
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
    ones come back with duration None and yt-dlp's reason as error (resolve skips them)."""
    r = _run(["--ignore-errors", "--print", "%(id)s\t%(duration)s\t%(channel)s\t%(title)s", "--", *ids])
    got = {row["id"]: row for row in _rows(r.stdout, ["id", "duration", "channel", "title"])}
    why = {m.group(1): reason(m.group(2)) for m in re.finditer(r"^ERROR: \[youtube\] ([\w-]{11}): (.*)$",
                                                               r.stderr, re.M)}
    return [{**(got.get(v) or {"id": v, "duration": None, "channel": "", "title": "[Unavailable video]",
                                "error": why.get(v, "")}), "index": n} for n, v in enumerate(ids, 1)]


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


def _unsigned(o):
    if isinstance(o, dict):
        return {k: _unsigned(v) for k, v in o.items() if not (isinstance(v, str) and SIGNED_LINK.match(v))}
    if isinstance(o, list):
        return [_unsigned(v) for v in o if not (isinstance(v, str) and SIGNED_LINK.match(v))]
    return o


def cleaned_info(info):
    """An info.json's data without the signed links and captions (see INFO_DROP)."""
    out = {k: v for k, v in info.items() if k not in INFO_DROP}
    if isinstance(out.get("formats"), list):
        out["formats"] = [{k: f[k] for k in FORMAT_KEEP if k in f} for f in out["formats"] if isinstance(f, dict)]
    return _unsigned(out)


def clean_info(path, write=True):
    """Strip one .info.json of its signed links, in place (write=False: only measure).
    -> (changed, bytes before, bytes after); None if it's missing or unreadable."""
    try:
        before = os.path.getsize(path)
        with open(path, encoding="utf-8") as fh:
            info = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(info, dict):
        return None
    clean = cleaned_info(info)
    if clean == info:
        return False, before, before
    if not write:
        return True, before, len(json.dumps(clean, ensure_ascii=False).encode("utf-8"))
    save_json(path, clean, indent=None)
    return True, before, os.path.getsize(path)


def _strip_links(path):
    """clean_info right after yt-dlp wrote the file; True once it's clean. A file another program
    holds open stays as it is for now (`mixarchive clean-info` does it later): never a reason to
    fail or hide a download's own outcome, such as the bot check."""
    try:
        return clean_info(path) is not None
    except OSError:
        return False


def fetch_info(video_id, dest_dir, comments=True):
    """Write <dest_dir>/<id>.info.json (with top comments) and return its path."""
    os.makedirs(dest_dir, exist_ok=True)
    args = ["--skip-download", "--write-info-json", "-o",
            os.path.join(dest_dir, "%(id)s.%(ext)s")]
    if comments:
        args += ["--write-comments", "--extractor-args",
                 "youtube:max_comments=150,all,0;comment_sort=top"]
    _run(args + ["--", video_id], check=True)
    path = os.path.join(dest_dir, f"{video_id}.info.json")
    _strip_links(path)
    return path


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
    ids, clean = list(video_ids), set()

    def strip_done(n=len(ids)):
        """The info files of the batch's first n videos, which yt-dlp is done with: as it moves on to
        the next one (the GUI's Stop ends this process at once, with no finally), then all of them."""
        for vid in ids[:n]:
            if vid not in clean and _strip_links(os.path.join(info_dir, f"{vid}.info.json")):
                clean.add(vid)
    try:
        return _run(args, log=log, total=len(ids), on_video=strip_done).returncode
    finally:                                # also when the bot check stops the batch
        strip_done()


def test_sign_in(s=None):
    """One request for a public video, signed in as s says (default: as set up). ("ok", its title),
    ("blocked", why) when YouTube still asks for the bot check, or ("failed", why): e.g. cookies
    yt-dlp can't read, which would fail every run."""
    try:
        r = _run(["--no-warnings", "--print", "%(title)s", "--", TEST_VIDEO], s=s)
    except SignInFailed as e:
        return "failed", str(e)
    except Blocked as e:
        return "blocked", f"YouTube asks to confirm it's not a bot ({reason(str(e))[:90]})"
    if r.returncode:
        return "failed", reason(error_line(r.stderr))
    return "ok", r.stdout.strip()


def stream_url(video_id, fmt="bv*[height<=720][vcodec^=avc1]"):
    r = _run(["-g", "-f", fmt, "--", video_id], check=True)
    return r.stdout.strip().splitlines()[0]
