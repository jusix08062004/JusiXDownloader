"""
Cross-platform PyInstaller build script for JusiX Downloader.
Supports Windows (.exe), macOS (.app / binary), and Linux (ELF binary).

Usage:
    python build.py            # onefile GUI build
    python build.py --onedir   # directory bundle build
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def build(onedir: bool = False) -> int:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller is not installed. Install it with: pip install pyinstaller", file=sys.stderr)
        return 1

    sep = ";" if sys.platform == "win32" else ":"
    images_arg = f"{ROOT / 'images'}{sep}images"

    if sys.platform == "win32":
        icon_file = ROOT / "images" / "icon.ico"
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
        print(f"\nBuild succeeded! Output in: {dist_dir}")
    return result.returncode


def main() -> None:
    parser = argparse.ArgumentParser(description="Build JusiX Downloader")
    parser.add_argument("--onedir", action="store_true", help="Create a directory bundle instead of a single file")
    args = parser.parse_args()
    sys.exit(build(onedir=args.onedir))


if __name__ == "__main__":
    main()
