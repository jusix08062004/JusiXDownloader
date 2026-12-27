import os
import sys

from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QStyleFactory

# Display name -> Qt style factory name
THEME_MAP: dict[str, str] = {
    "Fusion Light":      "Fusion",
    "Fusion Dark":       "Fusion",
    "Windows 11 Light":  "windows11",
    "Windows 11 Dark":   "windows11",
}

_DARK_THEMES = {"Fusion Dark", "Windows 11 Dark"}

_THEME_TOKENS: dict[str, dict[str, str]] = {
    "Fusion Light": {
        "bg":           "#F3F5F8",
        "surface":      "#FFFFFF",
        "control":      "#FFFFFF",
        "control_alt":  "#EAEEF4",
        "hover":        "#E6ECF5",
        "pressed":      "#D8E2F0",
        "border":       "#D4DCE6",
        "border_focus": "#2563EB",
        "text":         "#1E293B",
        "subtext":      "#64748B",
        "muted":        "#94A3B8",
        "accent":       "#2563EB",
        "accent_hover": "#1D4ED8",
        "accent_press": "#1E40AF",
        "status_bg":    "#EAEFF5",
        "disabled_bg":  "#E9EDF2",
        "disabled_fg":  "#94A3B8",
        "chevron_kind": "light",
    },
    "Fusion Dark": {
        "bg":           "#181B24",
        "surface":      "#212532",
        "control":      "#272C3B",
        "control_alt":  "#2D3344",
        "hover":        "#343B4F",
        "pressed":      "#1E222E",
        "border":       "#383F54",
        "border_focus": "#60A5FA",
        "text":         "#E2E8F0",
        "subtext":      "#94A3B8",
        "muted":        "#64748B",
        "accent":       "#3B82F6",
        "accent_hover": "#2563EB",
        "accent_press": "#1D4ED8",
        "status_bg":    "#13161E",
        "disabled_bg":  "#1D212C",
        "disabled_fg":  "#5C667D",
        "chevron_kind": "dark",
    },
    "Windows 11 Light": {
        "bg":           "#F3F3F3",
        "surface":      "#FFFFFF",
        "control":      "#FBFBFB",
        "control_alt":  "#EAEAEA",
        "hover":        "#EBEBEB",
        "pressed":      "#DCDCDC",
        "border":       "#D9D9D9",
        "border_focus": "#0067C0",
        "text":         "#1A1A1A",
        "subtext":      "#5C5C5C",
        "muted":        "#8A8A8A",
        "accent":       "#0067C0",
        "accent_hover": "#0058A5",
        "accent_press": "#00498A",
        "status_bg":    "#ECECEC",
        "disabled_bg":  "#EAEAEA",
        "disabled_fg":  "#9B9B9B",
        "chevron_kind": "light",
    },
    "Windows 11 Dark": {
        "bg":           "#1E1E1E",
        "surface":      "#252526",
        "control":      "#2D2D30",
        "control_alt":  "#333337",
        "hover":        "#3A3A3E",
        "pressed":      "#1A1A1C",
        "border":       "#3F3F46",
        "border_focus": "#0D6EFD",
        "text":         "#E4E4E4",
        "subtext":      "#A6A6A6",
        "muted":        "#767676",
        "accent":       "#0D6EFD",
        "accent_hover": "#0B5ED7",
        "accent_press": "#0A58CA",
        "status_bg":    "#171717",
        "disabled_bg":  "#202022",
        "disabled_fg":  "#666666",
        "chevron_kind": "dark",
    },
}


def is_dark_theme(theme_name: str) -> bool:
    return theme_name in _DARK_THEMES


def get_theme_tokens(theme_name: str) -> dict[str, str]:
    return _THEME_TOKENS.get(theme_name, _THEME_TOKENS["Fusion Light"])


def get_resource_path(relative_path: str) -> str:
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, relative_path)
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(project_root, relative_path)


def icon_path(base_name: str, theme_name: str) -> str:
    suffix = "-white" if is_dark_theme(theme_name) else "-black"
    candidate = get_resource_path(f"images/{base_name}{suffix}.svg")
    if os.path.exists(candidate):
        return candidate
    return get_resource_path(f"images/{base_name}.svg")


def _qss_path(relative_path: str) -> str:
    return get_resource_path(relative_path).replace("\\", "/")


def get_ssl_context():
    """Return an SSLContext backed by certifi CA bundle when available."""
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def get_ffmpeg_path() -> str:
    """Return full path to ffmpeg executable (system PATH, local, or bundled), or ''."""
    from core.ffmpeg_manager import detect_ffmpeg
    found, _source, path = detect_ffmpeg()
    return path if found else ""


def check_ffmpeg() -> bool:
    return bool(get_ffmpeg_path())


def apply_window_titlebar_theme(widget, theme_name: str) -> None:
    """Apply dark or light native Windows titlebar via DWM when supported."""
    if sys.platform != "win32" or widget is None:
        return
    try:
        import ctypes
        hwnd = int(widget.winId())
        if not hwnd:
            return
        dark = ctypes.c_int(1 if is_dark_theme(theme_name) else 0)
        dwmapi = ctypes.windll.dwmapi
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (Win11 / Win10)
            dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(attr),
                ctypes.byref(dark),
                ctypes.sizeof(dark),
            )
    except Exception:
        pass


def apply_theme(app, theme_name: str) -> None:
    qt_style = THEME_MAP.get(theme_name, "Fusion")
    style = QStyleFactory.create(qt_style)
    if style is None:
        style = QStyleFactory.create("Fusion")
    if style:
        app.setStyle(style)

    tokens = get_theme_tokens(theme_name)
    app.setPalette(_build_palette(tokens, is_dark_theme(theme_name)))
    app.setStyleSheet(_build_qss(tokens))

    for widget in app.topLevelWidgets():
        apply_window_titlebar_theme(widget, theme_name)


def _build_palette(tk: dict[str, str], dark: bool) -> QPalette:
    p = QPalette()
    bg = QColor(tk["bg"])
    surface = QColor(tk["surface"])
    control = QColor(tk["control"])
    text = QColor(tk["text"])
    accent = QColor(tk["accent"])
    dim = QColor(tk["disabled_fg"])

    p.setColor(QPalette.ColorRole.Window,          bg)
    p.setColor(QPalette.ColorRole.WindowText,      text)
    p.setColor(QPalette.ColorRole.Base,            surface)
    p.setColor(QPalette.ColorRole.AlternateBase,   QColor(tk["control_alt"]))
    p.setColor(QPalette.ColorRole.ToolTipBase,     surface)
    p.setColor(QPalette.ColorRole.ToolTipText,     text)
    p.setColor(QPalette.ColorRole.Text,            text)
    p.setColor(QPalette.ColorRole.Button,          control)
    p.setColor(QPalette.ColorRole.ButtonText,      text)
    p.setColor(QPalette.ColorRole.BrightText,      QColor("#F87171" if dark else "#DC2626"))
    p.setColor(QPalette.ColorRole.Link,            accent)
    p.setColor(QPalette.ColorRole.Highlight,       accent)
    p.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    p.setColor(QPalette.ColorRole.Mid,             QColor(tk["border"]))

    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText,      dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text,            dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText,      dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Highlight,       QColor(tk["border"]))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.HighlightedText, dim)
    return p


def _build_qss(tk: dict[str, str]) -> str:
    chev_kind = tk["chevron_kind"]
    chev_down = _qss_path(f"images/chevron-down-{chev_kind}.svg")
    chev_up = _qss_path(f"images/chevron-up-{chev_kind}.svg")
    check_icon = _qss_path("images/check-white.svg")

    return f"""
QMainWindow, QDialog {{
    background-color: {tk["bg"]};
    color: {tk["text"]};
}}
QWidget {{
    color: {tk["text"]};
}}
QLabel {{
    color: {tk["text"]};
    background: transparent;
}}
QLabel#pathLabel {{
    background-color: {tk["surface"]};
    color: {tk["text"]};
    border: 1px solid {tk["border"]};
    border-radius: 6px;
    padding: 4px 8px;
}}
QWidget#metaPanel {{
    background-color: {tk["surface"]};
    border: 1px solid {tk["border"]};
    border-radius: 8px;
}}
QLabel#thumbnailLabel {{
    background-color: {tk["control_alt"]};
    border: 1px solid {tk["border"]};
    border-radius: 6px;
}}
QMenuBar {{
    background-color: {tk["bg"]};
    color: {tk["text"]};
    border-bottom: 1px solid {tk["border"]};
    padding: 2px 6px;
}}
QMenuBar::item {{
    background: transparent;
    padding: 5px 10px;
    border-radius: 5px;
}}
QMenuBar::item:selected {{
    background-color: {tk["hover"]};
}}
QMenu {{
    background-color: {tk["surface"]};
    color: {tk["text"]};
    border: 1px solid {tk["border"]};
    border-radius: 8px;
    padding: 5px 4px;
}}
QMenu::item {{
    padding: 6px 22px 6px 10px;
    border-radius: 5px;
    margin: 1px 2px;
}}
QMenu::item:selected {{
    background-color: {tk["hover"]};
}}
QMenu::item:disabled {{
    color: {tk["disabled_fg"]};
}}
QMenu::icon {{
    padding-left: 6px;
}}
QMenu::separator {{
    height: 1px;
    background: {tk["border"]};
    margin: 4px 10px;
}}
QTextEdit, QLineEdit {{
    background-color: {tk["surface"]};
    color: {tk["text"]};
    border: 1px solid {tk["border"]};
    border-radius: 7px;
    padding: 6px 10px;
    selection-background-color: {tk["accent"]};
    selection-color: #FFFFFF;
}}
QTextEdit:focus, QLineEdit:focus {{
    border: 1.5px solid {tk["border_focus"]};
}}
QTextEdit:read-only, QLineEdit:read-only {{
    color: {tk["subtext"]};
}}
QComboBox {{
    background-color: {tk["control"]};
    color: {tk["text"]};
    border: 1px solid {tk["border"]};
    border-radius: 7px;
    padding: 5px 28px 5px 10px;
    min-height: 24px;
}}
QComboBox:hover {{
    border-color: {tk["border_focus"]};
}}
QComboBox:disabled {{
    background-color: {tk["disabled_bg"]};
    color: {tk["disabled_fg"]};
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 26px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: url("{chev_down}");
    width: 12px;
    height: 12px;
}}
QComboBox QAbstractItemView {{
    background-color: {tk["surface"]};
    color: {tk["text"]};
    border: 1px solid {tk["border"]};
    border-radius: 7px;
    selection-background-color: {tk["accent"]};
    selection-color: #FFFFFF;
    outline: 0;
    padding: 3px;
}}
QPushButton {{
    background-color: {tk["control"]};
    color: {tk["text"]};
    border: 1px solid {tk["border"]};
    border-radius: 7px;
    padding: 6px 14px;
    font-size: 12px;
    min-height: 22px;
}}
QPushButton:hover {{
    background-color: {tk["hover"]};
    border-color: {tk["border_focus"]};
}}
QPushButton:pressed {{
    background-color: {tk["pressed"]};
}}
QPushButton:disabled {{
    background-color: {tk["disabled_bg"]};
    color: {tk["disabled_fg"]};
    border-color: {tk["border"]};
}}
QPushButton[accent="true"] {{
    background-color: {tk["accent"]};
    color: #FFFFFF;
    border: 1px solid {tk["accent"]};
    font-weight: bold;
}}
QPushButton[accent="true"]:hover {{
    background-color: {tk["accent_hover"]};
    border-color: {tk["accent_hover"]};
}}
QPushButton[accent="true"]:pressed {{
    background-color: {tk["accent_press"]};
}}
QPushButton[accent="true"]:disabled {{
    background-color: {tk["disabled_bg"]};
    color: {tk["disabled_fg"]};
    border-color: {tk["border"]};
}}
QProgressBar {{
    background-color: {tk["control_alt"]};
    border: 1px solid {tk["border"]};
    border-radius: 7px;
    text-align: center;
    color: {tk["text"]};
    min-height: 20px;
    font-size: 11px;
    font-weight: bold;
}}
QProgressBar::chunk {{
    background-color: {tk["accent"]};
    border-radius: 6px;
}}
QStatusBar {{
    background-color: {tk["status_bg"]};
    color: {tk["subtext"]};
    border-top: 1px solid {tk["border"]};
    font-size: 11px;
}}
QStatusBar::item {{
    border: none;
}}
QGroupBox {{
    background-color: {tk["surface"]};
    border: 1px solid {tk["border"]};
    border-radius: 8px;
    margin-top: 12px;
    padding-top: 10px;
    color: {tk["subtext"]};
    font-size: 11px;
    font-weight: bold;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: {tk["subtext"]};
}}
QCheckBox {{
    color: {tk["text"]};
    spacing: 8px;
    background: transparent;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border: 1.5px solid {tk["border"]};
    border-radius: 4px;
    background: {tk["control"]};
}}
QCheckBox::indicator:hover {{
    border-color: {tk["border_focus"]};
}}
QCheckBox::indicator:checked {{
    background-color: {tk["accent"]};
    border-color: {tk["accent"]};
    image: url("{check_icon}");
}}
QSpinBox {{
    background-color: {tk["control"]};
    color: {tk["text"]};
    border: 1px solid {tk["border"]};
    border-radius: 7px;
    padding: 5px 24px 5px 10px;
    min-height: 24px;
}}
QSpinBox:focus {{
    border: 1.5px solid {tk["border_focus"]};
}}
QSpinBox::up-button, QSpinBox::down-button {{
    subcontrol-origin: border;
    width: 20px;
    background: {tk["control_alt"]};
    border-left: 1px solid {tk["border"]};
}}
QSpinBox::up-button {{
    subcontrol-position: top right;
    border-top-right-radius: 6px;
    border-bottom: 1px solid {tk["border"]};
}}
QSpinBox::down-button {{
    subcontrol-position: bottom right;
    border-bottom-right-radius: 6px;
}}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{
    background: {tk["hover"]};
}}
QSpinBox::up-arrow {{
    image: url("{chev_up}");
    width: 10px;
    height: 10px;
}}
QSpinBox::down-arrow {{
    image: url("{chev_down}");
    width: 10px;
    height: 10px;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {tk["border"]};
    border-radius: 4px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: {tk["muted"]};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {tk["border"]};
    border-radius: 4px;
    min-width: 24px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {tk["muted"]};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}
QToolTip {{
    background-color: {tk["surface"]};
    color: {tk["text"]};
    border: 1px solid {tk["border"]};
    border-radius: 5px;
    padding: 4px 8px;
}}
"""
