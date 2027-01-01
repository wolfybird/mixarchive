<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wolfybird/mixarchive/main/docs/img/logo-dark.png">
    <img alt="mixarchive" src="https://raw.githubusercontent.com/wolfybird/mixarchive/main/docs/img/logo-light.png" width="364">
  </picture>
</h1>

Archive YouTube channels, playlists and long mixes (DJ sets, compilations, mixed CDs) as
tagged, level-matched, cover-art-equipped tracks, and put them straight into rekordbox as
playlists, ready to analyze and export to a USB stick for Pioneer DJ players.

[![Watch the mixarchive walkthrough on YouTube (11 minutes)](https://raw.githubusercontent.com/wolfybird/mixarchive/main/docs/img/walkthrough.png)](https://youtu.be/FwVTzx84aK8)

New here? Watch the walkthrough above, then start with [`docs/guide.html`](docs/guide.html): how
the pieces fit together from YouTube to the decks, setup, the day-to-day steps with screenshots,
where the backups are and how to undo things. This README is the reference.

> mixarchive is an independent project. It is not made, endorsed or supported by
> AlphaTheta or Pioneer DJ; rekordbox, CDJ and XDJ are trademarks of their owners. It
> writes to rekordbox's database only while rekordbox is closed, after saving a copy, but
> keep your own backups. Download and play only what you have the right to: YouTube's
> terms limit downloading, and playing music in public needs the licences that apply where
> you play.

Built and tested on Windows 10 with rekordbox 7; runs on macOS too.

## Install

**The quickest way is to download the app.** It needs nothing else installed: Python, yt-dlp,
ffmpeg and deno are inside. Get it from the
[latest release](https://github.com/wolfybird/mixarchive/releases/latest):
- **Windows 10 or 11:** `mixarchive-VERSION-windows.zip`. Unzip it anywhere and double-click
  `mixarchive.exe` in the folder. The first time, Windows may say "Windows protected your PC",
  because the app isn't signed with a paid certificate: click **More info**, then **Run anyway**.
- **macOS 14 or newer:** `mixarchive-VERSION-macos-apple-silicon.dmg` for M1 and later Macs,
  `mixarchive-VERSION-macos-intel.dmg` for Intel ones. Open it and drag mixarchive into
  Applications. The first time, macOS won't open it, because it isn't notarized by Apple. On
  macOS 15 or newer, click Done, then go to **System Settings > Privacy & Security** and click
  **Open Anyway**. On macOS 14, right-click it and choose **Open**.

Each download has a read-me with these steps. To update, download the new one and replace the
old; your settings and music are kept elsewhere (below), so they stay. The command line comes
with it: `mixarchive-cli.exe` in the Windows folder, and
`/Applications/mixarchive.app/Contents/MacOS/mixarchive` on macOS. The app's yt-dlp is the one
it was built with, so when YouTube changes something and downloads fail, the fix is a newer
mixarchive download (or the Python install below, which can update yt-dlp on its own).

**Or install it with Python,** on any system. You need Python 3.11 or newer (`python --version` shows yours; get one from
[python.org](https://www.python.org/downloads/), `winget install Python.Python.3.14` on Windows
or `brew install python@3.14` on macOS) and ffmpeg (`winget install ffmpeg` on Windows,
`brew install ffmpeg` on macOS). Then, in a terminal:

```
python -m pip install --user pipx
python -m pipx ensurepath
```

open a new terminal (so the commands are on PATH), and:

```
pipx install mixarchive
mixarchive-app
```

`mixarchive-app` opens mixarchive in a window of its own (see [GUI](#gui)); `mixarchive`
is the command line. pipx gives mixarchive an environment of its own; `pip install
mixarchive` into any virtual environment works too. Either way it brings every Python
package mixarchive uses (the list is in `pyproject.toml`): yt-dlp and deno for downloads,
pyrekordbox for rekordbox's database, pywebview for the window, and the libraries for tags,
cover art and audio checks. What isn't a Python package comes separately: ffmpeg (above)
and, only for the uploads YouTube refuses without a PO token, the provider server that the
included yt-dlp plugin talks to (see the PO token note in [Setup from a clone](#setup-from-a-clone)).

**On an older Python** (3.10 or before), pip and pipx stop with `Could not find a version
that satisfies the requirement mixarchive`, after a line ending in `Requires-Python >=3.11`.
Install a newer Python as above and run the commands again in a new terminal, or let pipx
fetch one just for mixarchive, leaving your other Python as it is:

```
pipx install --python 3.14 --fetch-python missing mixarchive
```

(Older pipx versions call that option `--fetch-missing-python`.)

**On Python 3.15**, a plain install leaves out pyrekordbox, which handles rekordbox's database (`rbsync`, `files`, `merge`, `monitor`).
- **Why:** its database driver, sqlcipher3-wheels, has no ready-made build for 3.15 yet. pip would compile it, which takes several minutes with no output and needs a C compiler (on Windows, Microsoft's C++ Build Tools).
- **Option 1:** install with Python 3.14 instead: `pipx install --python 3.14 --fetch-python missing mixarchive`.
- **Option 2:** opt in to the compile: `pipx install "mixarchive[rekordbox]"`. pip keeps the compiled driver, so it compiles only once per driver version.

The newest code that isn't released yet installs from GitHub:
`pipx install "git+https://github.com/wolfybird/mixarchive"`.

Your collections go in `Music\mixarchive` in your home folder unless you pick another
**music folder** before adding the first one (on the Add screen, or `library_root` in
`settings.json`). mixarchive's own files - settings, the list of collections, caches - are in
`%APPDATA%\mixarchive` on Windows, `~/Library/Application Support/mixarchive` on macOS and
`~/.local/share/mixarchive` on Linux; set `MIXARCHIVE_HOME` to use another folder. The
**About** button shows which folder this copy uses and how many collections are in it: two
copies with different folders (say, one from pip and one from a clone) each see only their own.

**Updating:** once a day mixarchive checks whether a newer mixarchive or yt-dlp is out, and the
**About** button gets a dot when one is. About shows both versions, a **Check for updates**
button, and an **Update** button for what this copy can update itself: the yt-dlp that came
with it (or one in a virtual environment), and mixarchive itself on pip and pipx installs (then
reopen it). The app has yt-dlp built in, so it gets a link to the newest app instead. `mixarchive upgrade` does the
same from the command line (`--check` only looks, `--ytdlp` updates yt-dlp alone). When YouTube
changes something and downloads start failing, a newer yt-dlp is usually the fix, before a new
mixarchive is out, and a failing download says so. If every download fails with "Sign in to
confirm you're not a bot", a newer yt-dlp won't help: see
[YouTube's bot check](#youtubes-bot-check-and-signing-in).

## Day to day

```
mixarchive add https://www.youtube.com/@somelabel --label "Some Label" --genre House
mixarchive add https://youtu.be/VIDEOID https://youtu.be/OTHERID      # -> YouTube picks
mixarchive update            # every collection: new uploads -> download -> split -> rbsync
```

then in rekordbox: *mixarchive › Not analyzed yet*, Ctrl+A, right-click › Analyze Track;
then export the playlists you want to the USB stick. `update` leaves rekordbox alone while
it's open (it says so) - close it and run `mixarchive rbsync`.

`mixarchive` here is the command pip installs; in a clone (below) it's `mixarchive.bat`
(or `venv\Scripts\python -I -m mixarchive`), on macOS `./mixarchive.sh`.

## GUI

`mixarchive gui` opens the workflow in the browser (served on 127.0.0.1 only; the address
carries a random token, so other pages can't drive it - keep its window open while you use
it). `mixarchive app` (or `mixarchive-app`) opens it in a window of its own instead
(pywebview: Edge WebView2 on Windows, WebKit on macOS). The window
won't close while a command is running - press Stop first.

Both open on **classic**. The **Design** menu at the top switches between the designs, and
`--page NAME` opens on another one:

| design | |
|---|---|
| `classic` (default) | the tabbed page, with skins and a dark switch (below) |
| `hybrid` | the radio header over the panel body |
| `radio` | black, thin rules, condensed caps; NOW and NEXT rows under the menu |
| `panel` | light grey, lowercase; the five steps as hardware-style keys beside a status screen |
| `music` | dark sidebar, album-style collection cards, the running command in a player bar |

Hybrid, radio and panel are built around the pipeline: **1 Add, 2 Update, 3 Sync,
4 Analyze, 5 USB**, each with a live count, and *Next* points at the first step with work
waiting ("Update · 5 mixes to fetch", "Sync · close rekordbox first"). The classic page's
tabs are **Collections**, **Add sources**, **rekordbox** (including Merge playlists) and
**Library files** (the `files` tool below); merging and the files tool are only there for
now.

**Where things live:** Library files opens with a map of everything mixarchive keeps and
where: how the music moves (YouTube, the collections, rekordbox's database, the players'
exports) and each backup (`backups`, `usb_mirror` and `stick_snapshots` in `settings.json`,
and the copies of rekordbox's database it makes before each write), then one card per drive
with its free space (nearly full drives are flagged) and every folder on it, each with an Open
button. About › Where things live shows the same map in every design. In Collections, the
**Destination** column (in the other designs, a collection's Destination) shows where its
files go: its originals, a folder of tracks per format, and the rekordbox playlists the MP3
folder fills (a FLAC folder is a copy: rekordbox gets the MP3s).

Every design runs the CLI's own commands one at a time, with their output alongside;
anything that writes to rekordbox is disabled while rekordbox is open. While a command runs,
a progress bar shows the collection, the step and its count, with an estimate of the time
left once the step reports a count.

The classic page's header picks a **skin** and **light or dark**, both kept between runs:
- **Bare**: black and white with one acid accent;
- **Field**: grey panel, numbered keys, a green LCD; at night a dark body with a backlit
  LCD;
- under *more…*: **Classic** (the original look);
- until you pick one, the default skin (see below).

The **Dark** switch overrides the system's light or dark setting. `?skin=NAME` and
`?theme=light|dark` in the address override them for one visit.

**Winamp and Windows Media Player skins:** *more… › Winamp & WMP skins…* opens a panel with
two ways to add a classic Winamp skin (`.wsz`) or a Windows Media Player skin (`.wmz`):
- **Find skins** searches the Internet Archive, most downloaded first:
  - **Winamp**: its collection of over 100,000 of them, one per item. **Get** fetches one.
  - **Windows Media Player**: the items tagged as WMP skins. Many hold a whole set (one
    holds 175), so **Open** lists the skins in it, and **Get** fetches one.
- **Open a skin file** adds one you already have, or a `.zip` holding one.

From a Winamp skin, mixarchive takes:
- its colours: the playlist's text, background and highlight, and the visualizer's colours
  for the signals;
- its main window, as the backdrop;
- its title bar, across the top;
- its playlist window's frame, around the cards;
- its digits, for the numbers and the steps;
- its play and stop buttons, on the main buttons and Stop;
- its seek bar, for the progress bar.

From a WMP skin, it takes:
- its colours: the playlist's and the text's, else its art's;
- its main picture, as the backdrop, without the colour WMP leaves see-through.

**Backdrop** in the panel shows the skin's art **Tiled** (like an old desktop wallpaper),
**Big** (one picture) or **Off**.

Skins are other people's artwork. They're kept in mixarchive's data folder with their
credits (a Winamp skin's readme, a WMP skin's author and copyright), and nothing in a skin is
ever run: a WMP skin's scripts aren't even kept. Modern (`.wal`) Winamp skins aren't
supported. `?skin=winamp:ID` or `?skin=wmp:ID` opens one for a visit, and
`?backdrop=tile|big|off` picks the backdrop.

**The default skin:** until you pick a skin, mixarchive uses **v2 Technics White Resting**, a Winamp skin by johnnyg0.
- It comes with mixarchive, from the Internet Archive's
  [Winamp skin collection](https://archive.org/details/winampskin_v2_technics_white_resting_by_johnnyg0).
- It is johnnyg0's artwork, not mixarchive's, and isn't covered by mixarchive's licence.
- It's listed first in the panel. **Remove** takes it out for good, and Bare and the others are a click away.
- If you made it and want it out of mixarchive, please [open an issue](https://github.com/wolfybird/mixarchive/issues).

To start the window with a double-click:
- **Windows:** `mixarchive-app.exe` starts it without a console window. pipx puts it in
  `%USERPROFILE%\.local\bin`, a clone in `venv\Scripts`; make a desktop or Start menu
  shortcut to it.
- **macOS, from a clone:** `./make_mac_app.sh` builds `~/Applications/mixarchive.app`,
  which runs the clone's venv, so code changes need no rebuild (rebuild it if you move the
  folder). It opens on classic; `./make_mac_app.sh radio` picks another design.

## Setup from a clone

For working on mixarchive itself, or running it from a folder of its own:

1. Python 3.11+:
   `py -3 -m venv venv` then `venv\Scripts\python -m pip install -e .`.
   On macOS: `python3 -m venv venv` then `venv/bin/python -m pip install -e .`;
   paths below that say `venv\Scripts\` are `venv/bin/` there.
2. ffmpeg, as in [Install](#install).
3. Run from a clone, mixarchive keeps its own files (`settings.json`, `library.json`,
   `cache`, `tools`) in the clone rather than the app-data folder. For settings, copy
   `settings.example.json` to `settings.json` and adjust it. Every key is optional:

   | key | default | |
   |---|---|---|
   | `ffmpeg`, `ffprobe` | on PATH, or where winget / Homebrew put them | full paths if they're elsewhere (a path that doesn't exist falls back to the search) |
   | `ytdlp` | the yt-dlp installed with mixarchive | |
   | `rbpython` | `rbvenv\Scripts\python.exe` if there is one, else mixarchive's own Python | the Python with pyrekordbox |
   | `library_root` | `Music\mixarchive` in your home folder | where a new library's collections go |
   | `usb_mirror` | none | a backup copy of your USB stick, if you keep one: `files` flags tracks rekordbox plays from inside it |
   | `stick_snapshots` | none | the folder you keep stick snapshots in (`rekfix snapshot`), for `monitor` |
   | `backups` | none | the backups `monitor` compares (see [Keeping tabs](#keeping-tabs-on-every-copy-monitor)) |
   | `openmpt123` | `tools\openmpt\openmpt123.exe` | only for MOD renders |
   | `library` | `library.json` | the list of collections (written by `add` / `init`) |
   | `youtube_cookies_browser`, `youtube_cookies_file` | none | a **spare** YouTube account for yt-dlp (`mixarchive youtube` sets them; see [YouTube's bot check](#youtubes-bot-check-and-signing-in)) |
   | `fetch_limit` | 100 | downloads per run, mixes and singles, across collections; the rest wait for the next run, and ones that keep failing go last (0 = no limit) |
   | `slow_from` | 10 | from this many videos in one fetch, they're 10-20 s apart (0 = never) |

   An `rbvenv` (a second environment with pyrekordbox, from when it needed a newer Python
   than the rest) is still used if it's there; a new setup doesn't need one.
4. The first collection decides where the library lives: by default `library_root`, or give
   it `--root`, e.g.
   `mixarchive add https://www.youtube.com/@somelabel --label "Some Label" --root "D:\DJ\Library\mixarchive\Some Label"`.
   Later collections go next to it (label collections in a `labels\` folder beside it).

yt-dlp needs deno for YouTube's JavaScript (installed with the package). Some videos
answer 403 unless the request carries a PO token; see yt-dlp's
[PO Token Guide](https://github.com/yt-dlp/yt-dlp/wiki/PO-Token-Guide). If a bgutil
provider is installed in `tools\bgutil-ytdlp-pot-provider` in mixarchive's own folder (see that project's own
instructions), mixarchive starts it on 127.0.0.1 when a download needs one. Videos YouTube
age-restricts need a signed-in account: they're left out unless yt-dlp signs in with a spare
one (see [YouTube's bot check](#youtubes-bot-check-and-signing-in)).

## Where things live

All collections live under one library root, e.g.

```
D:\DJ\Library\mixarchive\         <- one folder per collection; labels\<Label>\ for labels
D:\DJ\Library\_rekordbox backups\ <- copies of rekordbox's database before each write
```

`library.json` maps collection names to their folders; `move NAME NEWROOT` relocates one
(copy, size check, re-register; `--delete-old` compares every file with its copy first). Keep the library off the USB stick and out
of any backup copy of the stick: rekordbox's USB export re-files tracks as
`Contents\<Artist>\<Album>\`, and the next copy of the stick would bring them back as
second copies.

## Conventions

Every collection is one folder:

```
<collection>\
  originals\<title> [<id>].opus   best YouTube audio, never re-encoded
  _mixarchive\                    state (small, safe to sync)
    collection.json               settings (below)
    sources.json                  which YouTube upload each mix maps to (+ alternates)
    info\<id>.info.json           yt-dlp metadata incl. top comments (stream links removed; see Privacy)
    tracklists\<id>.txt           EDITABLE tracklist per mix - the source of truth for splits
    tracks.csv                    EDITABLE singles list (label channels)
    fetch_failures.json           downloads that failed in a row (they go last; see fetch_limit)
    splits.json                   what each mix's files were made from: split redoes a mix only when that changes
    art\                          square 600x600 covers (<id>_main.jpg, <id>_<NN>.jpg)
    modules.csv, modules\, renders\   (opt-in MOD renders)
  split\
    MP3 320\<Mix>\NN - Artist - Title.mp3      tracks
    MP3 320\_full mixes\<Mix>.mp3              whole mixes (tracklist in comments)
    MP3 320\tracklist.csv                      manifest incl. loudness + gain applied
    MOD renders\<Mix>\NN - Artist - Title (MOD render).mp3
```

- **Audio source**: YouTube Opus 251 (full band to ~20 kHz); AAC 140 (16 kHz low-pass) only
  when no Opus exists. YouTube serves nothing lossless.
- **Output**: MP3 320 CBR (plays on every CDJ/XDJ). Add `flac` to `formats` for 16-bit FLAC.
- **Normalization** (default on): each track gets one linear gain to **-14 LUFS**, capped so the
  true peak stays <= **-1 dBTP** - no limiter, dynamics untouched. Full mixes get one gain
  for the whole mix. YouTube decodes often peak above 0 dBFS, so this also stops clipping.
  Very dynamic tracks can land a few dB under -14 (peak-capped) rather than be squashed;
  rekordbox Auto Gain evens those out. `tracklist.csv` records measured LUFS / peak / gain.
- **Tags**: artist, title, album (= mix), album artist (DJ / channel), track n/total, genre,
  year, label (TPUB = rekordbox "Label"), comment with a YouTube link at the track's start time,
  square cover art.

## Label channels and playlists (singles + mixes)

`init NAME --root DIR --playlist URL [--playlist URL2] --label "Label" --genre G` takes
playlists and channel pages (`https://www.youtube.com/@channel/videos`). `resolve` sorts
every video:

- **single track** (shorter than `mix_min_sec`, 15 min) -> a row in `_mixarchive\tracks.csv`
- **mix** (longer) -> the usual tracklist file and split
- **skip**: unavailable, under 60 s, over 12 h (livestreams), a title matching `skip_titles`
  (trailer, teaser, preview, announcement, interview, ...), or a video another collection
  already archives (`skip_known`)

`tracks.csv` is the singles' source of truth (UTF-8 CSV, opens in Excel). Edit freely,
then re-run `split`: renamed rows are re-exported and the old file removed.

| column | |
|---|---|
| status | `ok`, `check` (no artist found), `dup` (same artist + title as a better upload: official audio > plain > video, then longest), `skip`; set `manual` to protect a hand-edited row from `resolve --force` |
| artist, title, album | parsed from the title: `Artist - Title`, `Artist 'Title'`, catalog numbers (`ABC039`, `- XYZ030`, `[LB007]`), `(Label, 1993)`, `[Official Audio]`, `\| Series` |
| year, year_src | `title` / `youtube` (music metadata) / `description` (the (P) line) / `upload` (fallback; off with `--no-upload-year` for archive labels whose uploads are decades after release) |
| part, start, end | a short video with real chapters becomes one row per track |

Singles export whole (one gain to -14 LUFS / -1 dBTP) to `split\MP3 320\<Label>\Artist - Title.mp3`
with album = label (or the series), rekordbox Label = label, and the YouTube title, link,
catalog number and upload date in the comment. Covers: when the thumbnail is a sleeve on a
flat backdrop or in black bars, the sleeve is cropped out; otherwise the frame is letterboxed.

`--kind track` / `--kind mix` limits any step to singles or mixes (e.g. fetch only singles).

## Adding sources

`add LINK...` takes channel pages (`youtube.com/@name`, `/channel/UC...`; any tab becomes
`/videos`), playlists (`playlist?list=`) and single videos (`youtu.be/ID`, `watch?v=`,
`shorts/`, or a bare id; a watch link inside a playlist counts as the video):

- a channel / playlist becomes a new collection named after it, in the library root.
  `--label L` makes it a label collection in `labels\L` (rekordbox Label = L); without one,
  a channel is a DJ's (album artist = the channel) and the rekordbox playlist is named
  after the channel / playlist. `--name`, `--genre`, `--album-artist`, `--root`,
  `--no-upload-year` as for `init`
- single videos go to the **youtube-picks** collection (`YouTube picks` in the library root,
  rekordbox playlist "YouTube picks"; created on first use). Short ones become singles
  (album artist = their own artist), long ones mixes with tracklists, as anywhere else.
  `--name X` with only videos makes / extends a picks collection called X instead
- `--to NAME` puts everything into an existing collection instead
- `--run` downloads + splits straight away; otherwise `update` does it later

Videos already archived in another collection are skipped as usual (`skip_known`).
Single videos live in `collection.json` as `source.videos`.

## YouTube's bot check and signing in

When YouTube distrusts a connection, it answers every video request with "Sign in to confirm
you're not a bot" (or, for its rate limit, "This content isn't available, try again later",
or with a captcha). Listing a channel still works, but nothing downloads. A newer yt-dlp
doesn't change that.

**What mixarchive does:**
- It **stops the run at the first one**, says so, and doesn't retry. Each request while YouTube
  asks keeps the check on, and trying another video or another client is just another request.
  `update` still syncs what the collections before it got into rekordbox. The app's classic
  page (the default) opens *Add sources › YouTube sign-in*; the other designs show the message
  in their console.
- It **paces big runs**: from `slow_from` videos in one fetch (10), they're 10-20 s apart, as
  yt-dlp's `-t sleep` preset does. A run downloads at most `fetch_limit` videos (100); the
  rest wait for the next `update`. Downloads that keep failing go after the others, so they
  can't use up a run.

**What you can do:**
- **Wait.** The check usually lifts by itself, often within hours to a few days.
- **Sign yt-dlp in with a spare YouTube account. Never use your main one:** YouTube can flag or
  close an account that's used this way. Any free account works; YouTube Premium isn't needed.
  1. In Firefox, open `about:profiles` and **Create a New Profile** (e.g. *youtube*). Launch it,
     sign in to YouTube there with the spare account, then **close that window**: while it's
     open, yt-dlp may not see the sign-in, or may not be able to read the profile at all. Use
     that profile only for this.
  2. `mixarchive youtube --browser firefox:youtube --test`, or in the app's *YouTube sign-in*
     card, pick the profile and press **Use it**. Either one makes a request to YouTube with
     the sign-in, then saves it if yt-dlp can use it.
  3. Later, `mixarchive youtube --test` (the card's **Test**) checks the *saved* sign-in. With
     nothing saved yet, it says so.

  The profile must be named: on its own, yt-dlp would read the browser's newest or default
  profile, most likely your main account's, so mixarchive refuses `--browser firefox`. Chrome,
  Edge and the other Chromium browsers lock their cookies on Windows, so yt-dlp often can't read
  them; a Firefox profile works. A cookies.txt file (Netscape format) works too: `--cookies FILE`.
  With `--test`, a new sign-in is saved only if yt-dlp can use it (the app's **Use it** always
  tests). `mixarchive youtube` shows how it's set up; `--off` stops signing in.

  If yt-dlp later can't read those cookies, runs stop with `!! YouTube sign-in` instead of
  failing every video. If the profile is open in Firefox, close it and run again. If the
  profile or the file is gone, set it up again, or `--off`.

Before 0.3.3, a video whose details were asked for during a bot check was marked "unavailable"
and never looked at again. `resolve` now looks at those once more. Age-restricted and private
ones that 0.3.2 saved look the same, so they get the one more look too; after it, each keeps its
reason.

## Tracklist files

`_mixarchive\tracklists\<video id>.txt` - edit freely, then re-run `split`:

```
@album: Some DJ - Studio Mix (1996)
@album_artist: Some DJ
@year: 1996
00:00:00 First Artist - First Track {1995} {label: First Label}
00:07:51 Second Artist - Second Track (Some Remix) {1996} {label: Second Label}
--:--:-- Some Artist - Untimed Track     <- blocks splitting until given a time
```

Mixes with any `--:--:--` line get only a full-mix file until every line has a time.
`tracklists --force` refreshes the track lines but keeps your `@album/@album_artist/@year/@genre`.

Channels that write titles in styled Unicode letters (`𝗟𝗢𝗦𝗧 𝗢𝗖𝗘𝗔𝗡 沈殿`) show up blank or
as boxes on many DJ players. `"plain_titles": true` in collection.json makes new tracklists,
files and tags use plain letters instead (`LOST OCEAN 沈殿`); accents and kanji are kept.
Set it before a collection's first `split`: on one already split, the next `split` writes
plain-named copies next to the old files.

Where tracklists come from, best first: YouTube chapters -> timestamps in the description ->
per-track **lengths** whose total matches the mix (CD listings, also borrowed from sibling
uploads in the same collection, +-15 s and >=50% track overlap) -> timestamped top comments ->
silent gaps (unmixed CDs: clustered silences within 30 s merge, longest wins; used only when
there are exactly N-1 gaps) -> untimed lists.

Downloads retry YouTube's intermittent 403s; a mix that still fails is skipped and listed so
the rest of the batch finishes - just re-run `fetch`. YouTube's bot check is the exception: it
stops the run (see above). As a last resort a download falls back
to the HLS copy of AAC 128k (format 234: same audio as 140, 16 kHz low-pass).

## Commands

| command | does |
|---|---|
| `init NAME --root DIR (--playlist URL... \| --local DIR [--exclude RE]) [--genre G] [--album-artist A] [--label L] [--no-upload-year] [--modrender] [--frames-art]` | create a collection (`--playlist` repeats; channel `/videos` pages work) |
| `resolve NAME [--pick "substring=VIDEOID"]` | find each mix's upload (search + duration match for local files), pick the one with the best tracklist |
| `tracklists NAME [--years CSV] [--force]` | write the editable tracklists |
| `fetch NAME` | download originals; move old local files to `_old 128k` |
| `art NAME` | square covers (thumbnail letterboxed; `frames` mode crops each track's on-screen info box) |
| `split NAME [--only X] [--formats mp3,flac] [--jobs N] [--force]` | cut + normalize + tag the mixes whose files are missing or out of date (an edited tracklist, a new original or cover, other tags or loudness settings); `--force` redoes every mix |
| `modmatch NAME` / `modrender NAME` | opt-in tracker music: Modland match, libopenmpt render |
| `status NAME` | per-mix progress |
| `verify NAME [--sample N]` | every split decodes, has the right length, tags + cover; re-measures a sample's loudness |
| `run NAME` | everything above in order |
| `add LINK... [--to NAME] [--label L] [--genre G] [--name N] [--root DIR] [--run]` | add channels / playlists (new collections) or videos (youtube-picks) |
| `update [NAME...] [--no-rbsync]` | `run` for every collection (or those named), then `rbsync` if rekordbox is closed |
| `youtube [--browser BROWSER:PROFILE \| --cookies FILE \| --off] [--test]` | sign yt-dlp in with a spare YouTube account, for YouTube's bot check (above); with `--test`, saved only if yt-dlp can use it |
| `files status \| audit \| verify \| relocate \| move \| flac \| undo \| flaccopy \| silence ...` | the files behind rekordbox's whole collection (below) |
| `monitor [--list CODE] [--all] [--deep] [--stick DIR] [--last]` | compare every copy of the library (rekordbox, its files, the backups, the sticks) and say where they disagree (below) |
| `gui [--port N] [--page NAME]` | the browser GUI (design: hybrid, radio, panel, music or classic) |
| `app [--port N] [--page NAME]` | the same GUI in a window of its own (pywebview) |
| `list` | known collections |
| `move NAME NEWROOT [--delete-old]` | relocate a collection (copy, check sizes, re-register; `--delete-old` compares every file byte for byte before removing the old copy) |
| `clean-info [NAME...] [--apply]` | remove the stream links (signed for your IP address) from info files written before 0.3.6 (see Privacy); without `--apply` it only reports |
| `upgrade [--check] [--ytdlp]` | update yt-dlp, and mixarchive itself on pip and pipx installs, to the newest versions on PyPI; `--check` only says what's newer |
| `rbsync [NAME...] [--dry-run]` | put tracks + playlists straight into rekordbox's database (rekordbox closed); default: all collections |
| `rbxml [NAME...] [--out PATH]` | the same playlists as a rekordbox XML file, for a manual import instead |
| `merge SOURCE --into TARGET [--apply] [--keep-source]` | merge one rekordbox playlist into another (below; rekordbox closed) |

All steps skip finished work; `--force` redoes it, `--only a,b` limits to matching mixes.

## Into rekordbox and onto the USB

Close rekordbox, then `mixarchive rbsync`. It writes into rekordbox's own database
(`%APPDATA%\Pioneer\rekordbox\master.db`, via pyrekordbox):

- a `mixarchive` playlist folder with one playlist per collection. Each holds the
  collection's splits (mix tracks + singles); a mix without a timed tracklist contributes
  its full-mix file instead, so a USB export never carries a mix alongside its own tracks.
  MOD renders get their own playlist. Two collection.json settings change that:
  `"full_mixes": true` lists every mix by its full mix instead (for when its splits live in
  playlists of your own), and `"mix_playlists": {"<mix>": "<playlist>"}` moves a mix to a
  playlist of its own, its splits then its full mix. Playlists are rewritten to match on every run, except
  that tracks you dragged into one yourself stay (after the collection's own, in your order;
  rbsync remembers what it put there in `cache\rbsync_written.json` and only ever removes
  those). Other playlists, including your own inside that folder, are never touched
- new files are added to the collection with their tags, label and cover
- files a re-split changed (size differs) get tags, cover and size refreshed, like Reload
  Tag; cues, beat grids and analysis stay
- files a tracklist / tracks.csv edit renamed are followed: the existing rekordbox entry
  (matched by the YouTube link + start time in its comment) is pointed at the new name,
  so its cues aren't lost to a fresh copy
- `mixarchive / Not analyzed yet` lists every synced track rekordbox hasn't analyzed. Open
  it, Ctrl+A, right-click > Analyze Track. It disappears once it's empty

`master.db` and `masterPlaylists6.xml` are copied to `_rekordbox backups\<date> rbsync\`
(next to the library root) before each write; the last 10 are kept. To undo a sync, close
rekordbox and copy them back. A run with nothing to do writes nothing. `--dry-run` shows
what would change. Entries under the library whose file mixarchive removed (a single
that became a dup or skip) are reported, not deleted; they show as missing in rekordbox.

`rbxml` remains for a manual route: it writes the same playlists as `rekordbox.xml` in the
library root for rekordbox xml > Import Playlist. Use one route or the other; importing the
XML after `rbsync` adds a second set of playlists.

Both print each playlist's size, for planning what fits on the USB stick.

rekordbox has no way to start an analysis from outside, so analyzing stays a click in
rekordbox. Closing rekordbox stops an analysis midway; the next `rbsync` shrinks *Not
analyzed yet* to what's left. When a re-split changes the audio behind a file rekordbox
already analyzed (same name, or a followed rename, but a different length), `rbsync` adds
it to *mixarchive › Re-analyze (audio changed)*: analyze those again, then delete that
playlist. Old split files that no longer exist show as missing in rekordbox - remove them
with *File › Display All Missing Files*.

mixarchive never writes to the USB stick; rekordbox's export does.

## Merging playlists (`merge`)

`mixarchive merge "Some Label (old)" --into "mixarchive / Some Label"` (or the rekordbox tab
of the GUI) merges one rekordbox playlist into another (rbmerge.py, with pyrekordbox like rbsync).
Name a playlist by its name, or by its path with ` / ` when the name is used twice.

- the target keeps its tracks in its order; the source's follow in theirs; a track listed
  twice is listed once
- copies of the same recording (same words in the name, similar length, then confirmed
  by ear: the first 4 minutes correlated) keep only the best copy: WAV / AIFF, then FLAC,
  then the highest bitrate. Tracks rbsync put in a mixarchive target always stay; a copy
  of yours stays next to them only if it's lossless or at least 320 kbps (a bought file),
  so lower-bitrate rips of what mixarchive has go
- the copies that go leave the playlist, not the collection (play histories keep them);
  their cues and hot cues are copied to the copy that stays, shifted by the measured
  offset (not where it already has one there, or the hot cue pad is taken)
- the source playlist is deleted (`--keep-source` keeps it). One of mixarchive's own
  playlists can't be the source: Sync would bring it back. Tracks merged into a mixarchive
  playlist stay there on later Syncs (after mixarchive's own)

Without `--apply` it only reports, with every copy it found and where its cues go. With
it, master.db and masterPlaylists6.xml are copied to `_rekordbox backups\<date> merge\` first
with `plan.csv` (every track's fate); to undo, close rekordbox and copy them back. The USB
stick isn't touched: export the merged playlist again and delete the old one from the stick.

## rekordbox's files (`files`)

`mixarchive files COMMAND` works on rekordbox's whole collection, not only mixarchive's
(rbfiles.py, with pyrekordbox like rbsync). Filters for every command: `--ext wav,aif,aiff`,
`--under DIR`, `--playlist NAME` (a folder includes what's below it), `--missing`.

| command | does |
|---|---|
| `status` | rekordbox open?, tracks, not analyzed, missing; mixarchive playlists; tracks / GB per location and format |
| `audit [--list] [--csv PATH]` | the same per location for the filtered tracks; `--list` prints each file + its playlists |
| `verify [--decode]` | each file exists with the size rekordbox recorded; `--decode` decodes them all (ffmpeg) |
| `relocate --search DIR...` | missing files: same name (+ size) found under DIR -> rekordbox points there |
| `move --to DIR [--layout keep\|flat\|playlist\|artist] [--copy]` | move (or copy) the files and repoint rekordbox; `playlist` files each under the smallest playlist holding it, `artist` under artist / album, `keep` keeps the folders below `--under` |
| `flac --to DIR [--layout ...]` | WAV / AIFF -> FLAC under DIR, rekordbox repointed (type FLAC, bitrate 0, new size, as rekordbox records FLACs). Each FLAC is decoded and compared sample for sample with its original first; tags + cover art come along, with rekordbox's title / artist / album / genre on top. Originals stay; 32-bit float files (FLAC can't hold them) are copied as they are. Older Pioneer players don't play FLAC: if you use them, keep WAV for rekordbox and use `flaccopy` for the backup instead |
| `undo JOURNAL.csv [--keep]` | reverse a relocate / move / flac; `--keep` points rekordbox back at the originals but leaves the copies / FLACs |
| `flaccopy --from DIR --to DIR` | keep `--to` a FLAC copy of the WAV / AIFF under `--from` (checked the same way; float files copied as they are; copies whose source is gone are deleted). Files only, rekordbox untouched - `backup_library.bat` runs it for `<library>\WAV` |
| `silence [--min-gap S] [--list] [--csv PATH] [--jobs N] [--cues --apply]` | silent gaps inside tracks, such as dropouts in a rip (below) |

`files silence` decodes each track (mono 8 kHz, ffmpeg, 8 at a time; about 4,000x realtime
on a desktop) and measures its level every 0.1 s over 0.4 s. A gap is a stretch of
`--min-gap` seconds (default 2) at least 30 dB under the track's typical level and under
-35 dBFS, between where the music first gets within 10 dB of typical and where it last is,
so quiet intros, fade-ins and endings don't count. Short blips inside a gap don't end it.
A gap is **dropout-like** when the level falls 20 dB or more into it, or half of it is digital
silence; otherwise it's a **quiet passage** (breakdowns, dub drops). Files over 15 minutes
(mixes, tapes) and acapellas are reported apart. Results are cached in
`cache\silence_scan.json`, so a re-run scans only new or changed files. With `--cues --apply`
(rekordbox closed, master.db backed up first) it puts a memory cue named "gap N s" at each
dropout-like gap at least 20 s from either end, so you see it on the deck; a gap that
already has a memory cue within 1 s is skipped, so a re-run adds nothing twice.

relocate / move / flac / undo only report until `--apply`, and write only with rekordbox
closed. Cues, beat grids and analysis stay (pyrekordbox's `update_content_path` also rewrites
the path inside the analysis files, and rbfiles updates the size + md5 rekordbox keeps of
each analysis file in `contentFile`). Before writing, master.db, masterPlaylists6.xml and the
touched tracks' analysis files go to `_rekordbox backups\<date> files-<command>\` with a
`journal.csv` of every change - the input for `undo`. If anything fails midway the files are
put back, the analysis files restored and the database left as it was. Moves on one drive
are instant renames; to another drive the files are copied, checked, and the originals
deleted only after the database is committed.

`status` flags tracks that play from inside a backup copy of the USB stick (`usb_mirror`
in settings): that folder is a copy of the stick, not a library.

## Backup

`backup_library.bat LIBRARY BACKUP`, e.g. `backup_library.bat "D:\DJ\Library" "B:\DJ Backup"`,
mirrors the library to `BACKUP\Library` (robocopy /MIR, so files you deleted from the
library go from the backup too) and, while rekordbox is closed, rekordbox's own database
and analysis files (`%APPDATA%\Pioneer\rekordbox`) to `BACKUP\rekordbox`. Log:
`cache\backup_library.log`.

If the library has a `WAV` folder (WAV / AIFF for rekordbox), the backup leaves it out and
carries `WAV - FLAC backup` instead: the same audio as FLAC at about half the size,
refreshed by `files flaccopy` at the start of every backup. To restore a WAV from it:
`ffmpeg -i "x.flac" -c:a pcm_s16le "x.wav"` - `pcm_s24le` for 24-bit files (ffprobe shows
`bits_per_raw_sample`); left to its default ffmpeg would write 24-bit audio as 16-bit.

## Keeping tabs on every copy (`monitor`)

A DJ library ends up in several places: rekordbox's collection, the folders behind it,
backups of those, one or more USB sticks, and copies of the sticks. `mixarchive monitor`
compares them and says where they disagree, and how. It only reads. In the GUI it's the
**Monitor** tab (classic page). The **copies** pill in the header shows the last check's
result: green when everything agrees, otherwise how many findings to look at. Click the pill
to open the tab.

| place | what it checks |
|---|---|
| rekordbox | tracks whose file is missing, or isn't the size rekordbox recorded |
| each backup | files not copied yet or changed since, WAV / AIFF without their FLAC copy, rekordbox tracks in folders no backup covers, whether the backup drive has room for what's missing |
| each stick plugged in | its playlists against rekordbox's, cues that differ (set on the decks, or added in rekordbox since the export), the decks' play histories, audio and analysis files missing on the stick, export.pdb against exportLibrary.db, [rekfix](https://github.com/wolfybird/rekfix)'s structure check, and tracks whose audio exists only on the stick |
| stick backups | what's in `usb_mirror` and each copy under `stick_snapshots`. A deck history that none of them holds is flagged on its stick |

Each check is compared with the one before, so the report ends with what changed since
then, e.g. a stick's new deck histories. A stick that isn't plugged in is compared with
when it last was. `--list CODE` prints every item of one finding, e.g.
`monitor --list stick.cues-deck`. `--stick DIR` checks a folder (a snapshot) as if it were a
stick. A stick's cues are read again only for the analysis files that changed;
`--deep` reads everything again.

Backups are set up in `settings.json`. Each one is a folder copied to another, like
`backup_library.bat` does it:

```json
"stick_snapshots": "D:\\DJ\\Stick snapshots",
"backups": [
  {"name": "Library backup", "from": "D:\\DJ\\Library", "to": "B:\\DJ Backup\\Library",
   "skip": ["WAV"], "flac": {"WAV": "WAV - FLAC backup"}},
  {"name": "rekordbox backup", "from": "%APPDATA%\\Pioneer\\rekordbox", "to": "B:\\DJ Backup\\rekordbox"}
]
```

`skip` lists top folders the backup leaves out. `flac` names the folder that holds a
skipped folder's FLAC copies (`files flaccopy`), so those tracks still count as backed up.
Reports and caches go to `cache\monitor`.

## MOD renders (tracker collections, opt-in)

`modmatch` fuzzy-matches artist/title against the Modland index (cached monthly), with scene
aliases in `aliases.json` (e.g. `{"xsm": ["xtra spicy mike"]}`). `modules.csv` statuses:
`auto` (title + artist match), `check` (needs a look), `none`, and the hand-set
`manual` / `skip` (never overwritten). `modrender` renders with libopenmpt (A1200 filter
emulation, 50% stereo, 48 kHz; needs `openmpt123`) and **verifies each render's length
against the mix's track** (+-12% / 20 s), trying alternates and marking `mismatch` instead
of exporting a same-named different song.

## Privacy

mixarchive has no account, analytics or telemetry. Everything it keeps stays on your computer,
and it connects only to:

- **YouTube** (through yt-dlp), for the videos, their details and thumbnails; signed in with the
  spare account only if you set one up (`youtube`, above).
- **The Internet Archive**, when you browse or install a skin.
- **Modland**, only for collections with MOD renders turned on.
- **Google Fonts**, for the typefaces of the classic page.
- **PyPI**, at most once a day, to see whether a newer mixarchive or yt-dlp is out (the check
  sends nothing but a request for each package's version). About's "check once a day" turns
  it off (`check_updates` in `settings.json`); pressing Update downloads the new version from
  PyPI.

yt-dlp's info files (`_mixarchive\info\<id>.info.json`) list every stream link YouTube offered
for a video, and each link is signed for the IP address that downloaded it. The automatic
captions' links were most of each file. Since 0.3.6, mixarchive removes all those links once
yt-dlp has written a file (in a batch, as it moves on to the next video). Nothing it reads is
lost: titles, descriptions, chapters, comments and format details stay. For files from older
versions, or the one a stopped download was writing, `mixarchive clean-info` reports how much it
would remove, and `mixarchive clean-info --apply` removes it.

## Thanks

mixarchive is built on other people's work, and wouldn't exist without it:
- **[yt-dlp](https://github.com/yt-dlp/yt-dlp)** does every download and every channel and
  playlist listing. Its maintainers keep it working as YouTube changes, so when downloads
  break, a newer yt-dlp is the first thing to try. Its [EJS](https://github.com/yt-dlp/ejs)
  scripts, run by [Deno](https://deno.com), answer YouTube's JavaScript challenges.
- **[FFmpeg](https://ffmpeg.org)** does the audio work: decoding, cutting the mixes, measuring
  loudness and encoding the tracks.
- **[pyrekordbox](https://github.com/dylanljones/pyrekordbox)** opens rekordbox's encrypted
  database, which `rbsync`, `files`, `merge` and `monitor` are built on.
- [bgutil-ytdlp-pot-provider](https://github.com/Brainicism/bgutil-ytdlp-pot-provider) for PO
  tokens, [mutagen](https://github.com/quodlibet/mutagen) for tags,
  [Pillow](https://python-pillow.org) for cover art, [NumPy](https://numpy.org) for the silence
  scan and for matching copies by ear, [pywebview](https://pywebview.flowrl.com) for the window
  and [rekfix](https://github.com/wolfybird/rekfix) for the sticks' databases.
- The [Internet Archive](https://archive.org) keeps the Winamp and Windows Media Player skins
  the skin panel finds. Each skin is its artist's work; the default one is johnnyg0's.
- [Modland](https://ftp.modland.com)'s module index and
  [libopenmpt](https://lib.openmpt.org/libopenmpt/) for the MOD renders.
- The fonts' designers: Inter, Inter Tight, JetBrains Mono and Space Mono in the GUI, and
  Archivo and IBM Plex in the guide. The logo is drawn from Cyberwave 2000 by HipFonts (the
  icon and the name in the app) and Zen Dots by Yoshimichi Ohira (the name everywhere else).

Thank you to everyone who works on them.

## Buy us a coffee

lots of hard work went into the making, testing and refining of these DJ tools. if you're able to
do so, buy us a coffee or a drink to thank us, we'd greatly appreciate it! thank you for giving
them a try, we hope you enjoy using them and that they inspire creativity and save a lot of
trouble. have a good set and happy playing. ~rfrank

[Ko-fi](https://ko-fi.com/rfrank) · [Buy Me a Coffee](https://buymeacoffee.com/wolfybird)

## Licence

mixarchive is free software under the GNU General Public License, version 3 or (at your option)
any later version (GPL-3.0-or-later, see [LICENSE](LICENSE)). It comes with no warranty.
Releases up to 0.2.1 were published under the MIT licence.

The projects in [Thanks](#thanks) keep their own licences. pip installs these alongside
mixarchive: yt-dlp (Unlicense), yt-dlp-ejs (Unlicense, MIT and ISC),
deno (MIT), bgutil-ytdlp-pot-provider (GPL-3.0), pyrekordbox (MIT) with SQLAlchemy (MIT) and
sqlcipher3 (zlib), mutagen (GPL-2.0-or-later), Pillow (MIT-CMU), numpy (BSD-3-Clause),
pywebview (BSD-3-Clause) and rekfix (GPL-3.0-or-later). FFmpeg (LGPL or GPL, depending on the
build) and libopenmpt (BSD-3-Clause) are installed separately. The downloadable app bundles
these Python packages, Python itself, a GPL build of FFmpeg and PyInstaller's bootloader, and
lists every one with its licence text in the `THIRD-PARTY-NOTICES.txt` that comes with it. The fonts are under the SIL
Open Font Licence and load from Google Fonts, with system fonts as the fallback offline.
The logo's letters are outlines drawn from Cyberwave 2000 (HipFonts, licensed for the logo) and
Zen Dots (SIL Open Font Licence); neither font file is included.
Skins keep their artists' own terms. The default skin is the one piece of someone else's work
that ships inside mixarchive (see [GUI](#gui)).
