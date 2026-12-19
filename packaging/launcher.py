"""Entry point of the standalone app (packaging/mixarchive.spec, a PyInstaller build).

With no arguments (a double-click) it opens the app window. With arguments it is mixarchive's
command line. It also stands in for the Python a pip install would have, because mixarchive
runs its helpers as programs of their own (util.console_python, util.ytdlp_cmd):

    APP -m mixarchive ARGS       the command line: each job the window runs
    APP -m yt_dlp ARGS           yt-dlp
    APP path/to/script.py ARGS   a script: rbdb.py, rbfiles.py, rbmerge.py, rbmonitor.py

Python's own -I and -u in front are accepted. On Windows there are two programs:
mixarchive.exe has no console (the window, and any arguments go to `mixarchive app`), and
mixarchive-cli.exe is the command line, which the window also runs its jobs with.
"""
import io
import os
import sys

PY_FLAGS = {"-I", "-u", "-B", "-E", "-s", "-S", "-q"}
WINDOWED = os.name == "nt" and os.path.basename(sys.executable).lower() == "mixarchive.exe"


def setup():
    # nothing gets written inside the app: on macOS that would break the bundle's signature
    sys.dont_write_bytecode = True
    # ffmpeg, ffprobe and deno come in the app's tools folder: first on PATH, for mixarchive,
    # for yt-dlp and for everything they start (which inherit it, so it's added only once)
    tools = os.path.join(sys._MEIPASS, "tools")
    path = os.environ.get("PATH", "")
    if not path.startswith(tools + os.pathsep):
        os.environ["PATH"] = tools + os.pathsep + path
    # macOS: Python's SSL looks for certificates where the build machine's Python keeps them;
    # use the bundled certifi set instead (Windows reads its own certificate store)
    if sys.platform == "darwin" and not os.environ.get("SSL_CERT_FILE"):
        try:
            import certifi
            os.environ["SSL_CERT_FILE"] = certifi.where()
        except ImportError:
            pass


def unbuffered():
    """-u: output straight through (a pipe is otherwise written in 8 KB blocks), so the window
    shows each line as it comes. A console is left as it is."""
    for name, fd in (("stdout", 1), ("stderr", 2)):
        old = getattr(sys, name)
        if old is None or old.isatty():
            continue
        try:
            raw = io.FileIO(fd, "w", closefd=False)
        except OSError:
            continue
        setattr(sys, name, io.TextIOWrapper(raw, encoding=old.encoding, errors=old.errors, write_through=True))


def io_encoding():
    """PYTHONIOENCODING, which the frozen Python doesn't read itself: mixarchive sets utf-8 for
    the yt-dlp it starts, and reads its output back as utf-8."""
    encoding, _, errors = os.environ.get("PYTHONIOENCODING", "").partition(":")
    change = {k: v for k, v in (("encoding", encoding), ("errors", errors)) if v}
    for stream in (sys.stdout, sys.stderr):
        if change and stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(**change)
            except (LookupError, ValueError):
                pass


def cli(args):
    from mixarchive.cli import main
    sys.argv = ["mixarchive", *args]
    sys.exit(main(args))


def app(args):
    from mixarchive.cli import app_main     # a message box for an error that stops it
    sys.argv = [sys.argv[0], *args]
    app_main()


def main():
    setup()
    args = sys.argv[1:]
    flags = set()
    while args and args[0] in PY_FLAGS:
        flags.add(args.pop(0))
    if "-u" in flags or os.environ.get("PYTHONUNBUFFERED"):
        unbuffered()
    io_encoding()
    if args[:2] == ["-m", "mixarchive"]:
        return cli(args[2:])
    if args[:2] == ["-m", "yt_dlp"]:
        import yt_dlp
        sys.argv = ["yt-dlp", *args[2:]]
        return yt_dlp.main()
    if args and args[0].lower().endswith(".py") and os.path.isfile(args[0]):
        import runpy
        sys.argv = list(args)
        runpy.run_path(args[0], run_name="__main__")
        return
    args = [a for a in args if not a.startswith("-psn_")]     # older macOS Finder launches add one
    if not args or WINDOWED:
        return app(args)
    return cli(args)


if __name__ == "__main__":
    main()
