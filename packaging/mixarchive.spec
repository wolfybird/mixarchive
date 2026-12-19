# PyInstaller spec for the standalone app: on Windows a folder with mixarchive.exe (the window)
# and mixarchive-cli.exe (the command line), on macOS mixarchive.app. Build from the repository
# root, with the Python mixarchive and PyInstaller are installed in, after fetch_tools.py:
#
#     python -m pip install . pyinstaller
#     python packaging/fetch_tools.py
#     python -m PyInstaller --noconfirm packaging/mixarchive.spec
#
# .github/workflows/standalone.yml does this on each platform, then packaging/smoke_test.py
# and packaging/package.py.
import os
import sys

from PyInstaller.utils.hooks import collect_submodules

HERE = os.path.dirname(os.path.abspath(SPEC))  # noqa: F821 (PyInstaller defines SPEC)
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(HERE, "build", "tools")
NOTICES = os.path.join(HERE, "build", "THIRD-PARTY-NOTICES.txt")
ICON = os.path.join(HERE, "icon.png")      # PyInstaller makes the .ico / .icns from it (Pillow)
sys.path.insert(0, ROOT)
import mixarchive  # noqa: E402  (this checkout's)

PKG = os.path.dirname(mixarchive.__file__)
VERSION = mixarchive.__version__
# run as scripts, by the app itself (launcher.py), so they're needed as files too
SCRIPTS = ("rbdb.py", "rbfiles.py", "rbmerge.py", "rbmonitor.py")

if not os.path.isdir(TOOLS) or not os.listdir(TOOLS):
    raise SystemExit(f"{TOOLS} is empty: run packaging/fetch_tools.py first")
if not os.path.isfile(NOTICES):
    raise SystemExit(f"{NOTICES} is missing: run packaging/notices.py first")

datas = [(os.path.join(PKG, f), "mixarchive") for f in sorted(os.listdir(PKG))
         if f.endswith((".html", ".js", ".wsz")) or f in SCRIPTS]
datas += [(NOTICES, "."), (os.path.join(ROOT, "LICENSE"), ".")]
binaries = [(os.path.join(TOOLS, f), "tools") for f in sorted(os.listdir(TOOLS))]

hiddenimports = (collect_submodules("mixarchive")      # the scripts' own imports come with them
                 + collect_submodules("pyrekordbox") + collect_submodules("rekfix")
                 + ["sqlcipher3", "sqlalchemy.dialects.sqlite", "certifi"])
if sys.platform == "win32":
    hiddenimports += ["webview.platforms.winforms", "webview.platforms.edgechromium", "clr"]
elif sys.platform == "darwin":
    hiddenimports += ["webview.platforms.cocoa"]

a = Analysis(  # noqa: F821
    [os.path.join(HERE, "launcher.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    # pywebview's other window toolkits, and test suites
    excludes=["tkinter", "_tkinter", "PyQt5", "PyQt6", "PySide2", "PySide6", "qtpy", "gi",
              "cefpython3", "IPython", "matplotlib", "pytest", "hypothesis"],
    optimize=0,      # keep docstrings: the command line's help is made from them
)
pyz = PYZ(a.pure)  # noqa: F821


def program(name, console):
    return EXE(  # noqa: F821
        pyz, a.scripts, [], exclude_binaries=True, name=name, console=console, icon=ICON,
        upx=False, strip=False, debug=False, argv_emulation=False)


if sys.platform == "win32":
    coll = COLLECT(program("mixarchive", False), program("mixarchive-cli", True),  # noqa: F821
                   a.binaries, a.datas, name="mixarchive", upx=False)
else:
    coll = COLLECT(program("mixarchive", False), a.binaries, a.datas, name="mixarchive", upx=False)  # noqa: F821
    app = BUNDLE(  # noqa: F821
        coll,
        name="mixarchive.app",
        icon=ICON,
        bundle_identifier="io.github.wolfybird.mixarchive",
        version=VERSION,
        info_plist={
            "CFBundleName": "mixarchive",
            "CFBundleDisplayName": "mixarchive",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "LSMinimumSystemVersion": "14.0",    # numpy's macOS builds need 14 (Sonoma)
            "LSApplicationCategoryType": "public.app-category.music",
            "NSHighResolutionCapable": True,
            "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},   # the window's own server
            "NSHumanReadableCopyright": "Free software under the GPL 3.0 or later",
        },
    )
