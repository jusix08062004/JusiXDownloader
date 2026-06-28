import os
import sys
import subprocess

from PyQt6.QtGui import QPalette, QColor
from PyQt6.QtWidgets import QStyleFactory

# Display name → Qt style factory name
THEME_MAP: dict[str, str] = {
    "Fusion Light":      "Fusion",
    "Fusion Dark":       "Fusion",
    "Windows 11 Light":  "windows11",
    "Windows 11 Dark":   "windows11",
}

_DARK_THEMES = {"Fusion Dark", "Windows 11 Dark"}


def is_dark_theme(theme_name: str) -> bool:
    return theme_name in _DARK_THEMES


def get_resource_path(relative_path: str) -> str:
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(project_root, relative_path)


def icon_path(base_name: str, theme_name: str) -> str:
    suffix = "-white" if is_dark_theme(theme_name) else "-black"
    candidate = get_resource_path(f"images/{base_name}{suffix}.svg")
    if os.path.exists(candidate):
        return candidate
    return get_resource_path(f"images/{base_name}.svg")


def check_ffmpeg() -> bool:
    try:
        cmd = ['where', 'ffmpeg'] if sys.platform == 'win32' else ['which', 'ffmpeg']
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        return result.returncode == 0
    except Exception:
        return False


def apply_theme(app, theme_name: str) -> None:
    qt_style = THEME_MAP.get(theme_name, "Fusion")
    style = QStyleFactory.create(qt_style)
    if style is None:
        style = QStyleFactory.create("Fusion")
    if style:
        app.setStyle(style)

    palette_fn = {
        "Fusion Light":     _palette_fusion_light,
        "Fusion Dark":      _palette_fusion_dark,
        "Windows 11 Light": _palette_win11_light,
        "Windows 11 Dark":  _palette_win11_dark,
    }.get(theme_name)

    if palette_fn:
        app.setPalette(palette_fn())
    else:
        app.setPalette(app.style().standardPalette())

    # Windows 11 Dark gets a full QSS for a polished dark look.
    # All other themes clear any leftover QSS.
    if theme_name == "Windows 11 Dark":
        app.setStyleSheet(_WIN11_DARK_QSS)
    else:
        app.setStyleSheet("")


# ---------------------------------------------------------------------------
# Palettes
# ---------------------------------------------------------------------------

def _palette_fusion_light() -> QPalette:
    """Clean modern light — cobalt-blue accent, neutral grays."""
    p = QPalette()
    accent = QColor(0, 103, 192)
    p.setColor(QPalette.ColorRole.Window,          QColor(240, 240, 240))
    p.setColor(QPalette.ColorRole.WindowText,      QColor(15,  15,  15))
    p.setColor(QPalette.ColorRole.Base,            QColor(255, 255, 255))
    p.setColor(QPalette.ColorRole.AlternateBase,   QColor(245, 245, 248))
    p.setColor(QPalette.ColorRole.ToolTipBase,     QColor(255, 255, 220))
    p.setColor(QPalette.ColorRole.ToolTipText,     QColor(15,  15,  15))
    p.setColor(QPalette.ColorRole.Text,            QColor(15,  15,  15))
    p.setColor(QPalette.ColorRole.Button,          QColor(225, 225, 225))
    p.setColor(QPalette.ColorRole.ButtonText,      QColor(15,  15,  15))
    p.setColor(QPalette.ColorRole.BrightText,      QColor(200, 0,   0))
    p.setColor(QPalette.ColorRole.Link,            accent)
    p.setColor(QPalette.ColorRole.Highlight,       accent)
    p.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
    dim = QColor(160, 160, 160)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText,      dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text,            dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText,      dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Highlight,       QColor(200, 200, 200))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.HighlightedText, dim)
    return p


def _palette_fusion_dark() -> QPalette:
    """Deep blue-gray dark — Catppuccin Mocha-inspired."""
    p = QPalette()
    accent  = QColor(137, 180, 250)
    text    = QColor(205, 214, 244)
    base    = QColor(24,  24,  37)
    mantle  = QColor(30,  30,  46)
    surface = QColor(49,  50,  68)
    p.setColor(QPalette.ColorRole.Window,          mantle)
    p.setColor(QPalette.ColorRole.WindowText,      text)
    p.setColor(QPalette.ColorRole.Base,            base)
    p.setColor(QPalette.ColorRole.AlternateBase,   mantle)
    p.setColor(QPalette.ColorRole.ToolTipBase,     base)
    p.setColor(QPalette.ColorRole.ToolTipText,     text)
    p.setColor(QPalette.ColorRole.Text,            text)
    p.setColor(QPalette.ColorRole.Button,          surface)
    p.setColor(QPalette.ColorRole.ButtonText,      text)
    p.setColor(QPalette.ColorRole.BrightText,      QColor(243, 139, 168))
    p.setColor(QPalette.ColorRole.Link,            accent)
    p.setColor(QPalette.ColorRole.Highlight,       accent)
    p.setColor(QPalette.ColorRole.HighlightedText, base)
    dim = QColor(108, 112, 134)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText,      dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text,            dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText,      dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Highlight,       QColor(69, 71, 90))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.HighlightedText, dim)
    return p


def _palette_win11_light() -> QPalette:
    """Windows 11 light — mica cool-white, Microsoft blue accent."""
    p = QPalette()
    accent = QColor(0, 103, 192)
    p.setColor(QPalette.ColorRole.Window,          QColor(243, 243, 243))
    p.setColor(QPalette.ColorRole.WindowText,      QColor(26,  26,  26))
    p.setColor(QPalette.ColorRole.Base,            QColor(255, 255, 255))
    p.setColor(QPalette.ColorRole.AlternateBase,   QColor(248, 248, 248))
    p.setColor(QPalette.ColorRole.ToolTipBase,     QColor(255, 255, 220))
    p.setColor(QPalette.ColorRole.ToolTipText,     QColor(26,  26,  26))
    p.setColor(QPalette.ColorRole.Text,            QColor(26,  26,  26))
    p.setColor(QPalette.ColorRole.Button,          QColor(231, 231, 231))
    p.setColor(QPalette.ColorRole.ButtonText,      QColor(26,  26,  26))
    p.setColor(QPalette.ColorRole.BrightText,      QColor(196, 43,  28))
    p.setColor(QPalette.ColorRole.Link,            accent)
    p.setColor(QPalette.ColorRole.Highlight,       accent)
    p.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
    dim = QColor(160, 160, 160)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText,      dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text,            dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText,      dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Highlight,       QColor(200, 200, 200))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.HighlightedText, dim)
    return p


def _palette_win11_dark() -> QPalette:
    """Windows 11 dark — mica-like dark surface, blue accent."""
    p = QPalette()
    accent = QColor(13, 110, 253)
    text   = QColor(224, 224, 224)
    p.setColor(QPalette.ColorRole.Window,          QColor(30,  30,  30))
    p.setColor(QPalette.ColorRole.WindowText,      text)
    p.setColor(QPalette.ColorRole.Base,            QColor(20,  20,  20))
    p.setColor(QPalette.ColorRole.AlternateBase,   QColor(30,  30,  30))
    p.setColor(QPalette.ColorRole.ToolTipBase,     QColor(37,  37,  37))
    p.setColor(QPalette.ColorRole.ToolTipText,     text)
    p.setColor(QPalette.ColorRole.Text,            text)
    p.setColor(QPalette.ColorRole.Button,          QColor(45,  45,  45))
    p.setColor(QPalette.ColorRole.ButtonText,      text)
    p.setColor(QPalette.ColorRole.BrightText,      QColor(255, 99,  71))
    p.setColor(QPalette.ColorRole.Link,            accent)
    p.setColor(QPalette.ColorRole.Highlight,       accent)
    p.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
    dim = QColor(100, 100, 100)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText,      dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text,            dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText,      dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Highlight,       QColor(50, 50, 50))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.HighlightedText, dim)
    return p


# ---------------------------------------------------------------------------
# Windows 11 Dark — full application stylesheet
# ---------------------------------------------------------------------------

_WIN11_DARK_QSS = """
QMainWindow, QDialog, QWidget {
    background-color: #1E1E1E;
    color: #E0E0E0;
}
QLabel {
    color: #E0E0E0;
    background: transparent;
}
QMenuBar {
    background-color: #1E1E1E;
    color: #E0E0E0;
    border-bottom: 1px solid #2D2D2D;
    padding: 2px 4px;
}
QMenuBar::item {
    background: transparent;
    padding: 4px 10px;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background-color: #3A3A3A;
}
QMenu {
    background-color: #252525;
    color: #E0E0E0;
    border: 1px solid #3A3A3A;
    border-radius: 8px;
    padding: 4px 0;
}
QMenu::item:selected {
    background-color: #3A3A3A;
    border-radius: 4px;
    margin: 0 3px;
}
QMenu::separator {
    height: 1px;
    background: #3A3A3A;
    margin: 4px 12px;
}
QTextEdit, QLineEdit {
    background-color: #252525;
    color: #E0E0E0;
    border: 1px solid #3A3A3A;
    border-radius: 6px;
    padding: 5px 8px;
    selection-background-color: #0D6EFD;
    selection-color: #FFFFFF;
}
QTextEdit:focus, QLineEdit:focus {
    border-color: #0D6EFD;
}
QComboBox {
    background-color: #252525;
    color: #E0E0E0;
    border: 1px solid #3A3A3A;
    border-radius: 6px;
    padding: 5px 10px;
    min-height: 24px;
}
QComboBox:hover {
    border-color: #555555;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
    background: transparent;
}
QComboBox QAbstractItemView {
    background-color: #252525;
    color: #E0E0E0;
    border: 1px solid #3A3A3A;
    border-radius: 6px;
    selection-background-color: #3A3A3A;
    selection-color: #E0E0E0;
    outline: 0;
    padding: 2px;
}
QPushButton {
    background-color: #2D2D2D;
    color: #E0E0E0;
    border: 1px solid #444444;
    border-radius: 7px;
    padding: 6px 18px;
    font-size: 12px;
    min-height: 24px;
}
QPushButton:hover {
    background-color: #3A3A3A;
    border-color: #555555;
}
QPushButton:pressed {
    background-color: #1A1A1A;
    border-color: #333333;
}
QPushButton:disabled {
    background-color: #1A1A1A;
    color: #555555;
    border-color: #2A2A2A;
}
QProgressBar {
    background-color: #2A2A2A;
    border: 1px solid #3A3A3A;
    border-radius: 6px;
    text-align: center;
    color: #E0E0E0;
    min-height: 20px;
    font-size: 11px;
}
QProgressBar::chunk {
    background-color: #0D6EFD;
    border-radius: 5px;
}
QStatusBar {
    background-color: #161616;
    color: #AAAAAA;
    border-top: 1px solid #2D2D2D;
    font-size: 11px;
}
QGroupBox {
    border: 1px solid #3A3A3A;
    border-radius: 8px;
    margin-top: 10px;
    padding-top: 6px;
    color: #AAAAAA;
    font-size: 11px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: #AAAAAA;
}
QCheckBox {
    color: #E0E0E0;
    spacing: 8px;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #444444;
    border-radius: 4px;
    background: #252525;
}
QCheckBox::indicator:checked {
    background-color: #0D6EFD;
    border-color: #0D6EFD;
}
QCheckBox::indicator:hover {
    border-color: #666666;
}
QSpinBox {
    background-color: #252525;
    color: #E0E0E0;
    border: 1px solid #3A3A3A;
    border-radius: 6px;
    padding: 5px 8px;
    min-height: 24px;
}
QSpinBox:focus {
    border-color: #0D6EFD;
}
QSpinBox::up-button, QSpinBox::down-button {
    background: #3A3A3A;
    border: none;
    border-radius: 3px;
    width: 18px;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {
    background: #4A4A4A;
}
QScrollBar:vertical {
    background: #1E1E1E;
    width: 8px;
    margin: 0;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #444444;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #555555;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal {
    background: #1E1E1E;
    height: 8px;
    border-radius: 4px;
}
QScrollBar::handle:horizontal {
    background: #444444;
    border-radius: 4px;
    min-width: 24px;
}
QScrollBar::handle:horizontal:hover { background: #555555; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QToolTip {
    background-color: #252525;
    color: #E0E0E0;
    border: 1px solid #3A3A3A;
    border-radius: 5px;
    padding: 4px 8px;
}
"""
