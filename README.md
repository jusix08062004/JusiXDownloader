# JusiX Downloader

[English](README.md) | [Русский](README-RU.md)

A modern cross-platform desktop video and audio downloader for YouTube and hundreds of other platforms, powered by **PyQt6** and **yt-dlp**.

## ✨ Features

- 🎬 **Video & Audio Downloads** from YouTube, Instagram, X/Twitter, TikTok, and other platforms supported by `yt-dlp`
- 📊 **Smart Format Inspector** — fetch available streams with video metadata, thumbnail preview, codec family, and file size, or use quick quality presets (144p–8K, MP4/MKV, MP3/M4A/Opus)
- 🎨 **4 Polished Themes** (`Fusion Light`, `Fusion Dark`, `Windows 11 Light`, `Windows 11 Dark`) with Windows dark titlebar support and theme-aware SVG icons
- 🌍 **10 Languages** — English, Russian (`Русский`), Uzbek (`O'zbek`), Turkmen (`Türkmençe`), Turkish (`Türkçe`), Kazakh (`Қазақша`), Azerbaijani (`Azərbaycanca`), Kyrgyz (`Кыргызча`), German (`Deutsch`), and Spanish (`Español`)
- 🧩 **Automatic FFmpeg Manager** — automatically detects `ffmpeg` in `PATH`, local app storage, or bundled directory; offers one-click download/extraction and removal without touching system environment variables
- 📈 **Live Download Progress** — real-time progress bar, download speed, ETA, and speed limit control
- 🔔 **System Tray Integration** — minimize to tray, themed tray menu with icons, live progress tooltip, and completion notifications
- 🔄 **Update Checker** — asynchronous check for new releases on GitHub

## 📋 Requirements

- Python 3.10+ (when running from source)
- `ffmpeg` (auto-detected in `PATH` or downloaded automatically inside the app for merging 1080p+ video/audio and MP3 extraction)
- Windows / macOS / Linux

## 🚀 Installation (from source)

1. Clone the repository:
```bash
git clone https://github.com/jusix08062004/JusiXDownloader.git
cd JusiXDownloader
```

2. Create and activate a virtual environment:
```bash
python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate
```

3. Install dependencies and run:
```bash
pip install -r requirements.txt
python main.py
```

## 📦 Building Standalone Binaries

Install `PyInstaller` and run the cross-platform build script:
```bash
pip install pyinstaller
python build.py
```
The compiled executable will be placed in `dist/`. Automated cross-platform builds for Windows, Linux, and macOS are configured in [.github/workflows/build.yml](.github/workflows/build.yml).

## 🧪 Running Tests

```bash
python -m unittest discover -s tests -v
```

## 📁 Project Structure

```
JusiXDownloader/
├── main.py                 # Application entry point
├── build.py                # Cross-platform PyInstaller build script
├── core/                   # Core logic
│   ├── config_manager.py   # Persistent INI configuration (QSettings)
│   ├── downloader.py       # Download worker thread (yt-dlp)
│   ├── ffmpeg_manager.py   # Automatic ffmpeg detection, download, and removal
│   └── updater.py          # Async GitHub Releases update checker
├── gui/                    # PyQt6 user interface
│   ├── ffmpeg_dialog.py    # Progress dialog for ffmpeg installation
│   ├── main_window.py      # Main window
│   ├── settings_dialog.py  # Settings dialog
│   └── tray_icon.py        # System tray icon & context menu
├── utils/                  # Utilities
│   ├── format_parser.py    # Async format & thumbnail fetcher
│   ├── helpers.py          # Theme palettes, QSS, DWM titlebar, paths
│   └── i18n.py             # Localization (ru, en, uz, tk, tr, kk, az, ky, de, es)
├── images/                 # App icons and theme-aware SVG icons
└── tests/                  # Unit and GUI smoke tests
```

## 📝 License

This project is licensed under the MIT License.

## 👤 Author

**JusiX** ([jusix08062004](https://github.com/jusix08062004))

---

**Version:** 1.3.0
