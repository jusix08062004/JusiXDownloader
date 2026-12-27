"""
Cross-platform PyInstaller build script for JusiX Downloader.
Supports Windows (.exe), macOS (.app), and Linux (ELF binary).

Usage:
    python build.py            # onefile on Windows/Linux, .app bundle on macOS
    python build.py --onedir   # directory bundle build
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def build(onedir: bool | None = None) -> int:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller is not installed. Install it with: pip install pyinstaller", file=sys.stderr)
        return 1

    if onedir is None:
        onedir = sys.platform == "darwin"

    sep = ";" if sys.platform == "win32" else ":"
    images_arg = f"{ROOT / 'images'}{sep}images"

    if sys.platform == "win32":
        icon_file = ROOT / "images" / "icon.ico"
    elif sys.platform == "darwin" and (ROOT / "images" / "icon.icns").exists():
        icon_file = ROOT / "images" / "icon.icns"
    else:
        icon_file = ROOT / "images" / "icon.png"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        "JusiXDownloader",
        "--onedir" if onedir else "--onefile",
        "--add-data",
        images_arg,
        "--icon",
        str(icon_file),
        "--collect-submodules",
        "yt_dlp",
        str(ROOT / "main.py"),
    ]

    print("Running:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=str(ROOT))
    if result.returncode == 0:
        dist_dir = ROOT / "dist"
        if sys.platform == "darwin":
            app_bundle = dist_dir / "JusiXDownloader.app"
            if app_bundle.exists():
                archive_base = dist_dir / "JusiXDownloader-macos"
                shutil.make_archive(str(archive_base), "zip", root_dir=str(dist_dir), base_dir="JusiXDownloader.app")
        print(f"\nBuild succeeded! Output in: {dist_dir}")
    return result.returncode


def main() -> None:
    parser = argparse.ArgumentParser(description="Build JusiX Downloader")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--onedir", action="store_true", help="Create a directory bundle")
    group.add_argument("--onefile", action="store_true", help="Create a single-file binary")
    args = parser.parse_args()
    onedir: bool | None = True if args.onedir else (False if args.onefile else None)
    sys.exit(build(onedir=onedir))


if __name__ == "__main__":
    main()
