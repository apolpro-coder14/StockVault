from datetime import datetime
import os
import shutil
import sys
import uuid
from pathlib import Path

from PyQt6.QtCore import Qt, QPointF, QRectF, QStandardPaths
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QCheckBox, QComboBox, QLabel, QStyle, QStyleOptionButton

APP_NAME = "StockVault"
APP_SUBTITLE = "Warehouse & Inventory Tracker"
APP_VERSION = "1.0.0"
GITHUB_REPO = "craftr-dev/StockVault"


def _is_writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / f".write_test_{uuid.uuid4().hex}"
        probe.touch()
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _resolve_base_dir() -> Path:
    if not getattr(sys, "frozen", False):
        return Path(__file__).resolve().parent

    if sys.platform == "win32":
        data_root = Path(
            os.environ.get("LOCALAPPDATA")
            or os.environ.get("APPDATA")
            or (Path.home() / "AppData" / "Local")
        )
    elif sys.platform == "darwin":
        data_root = Path.home() / "Library" / "Application Support"
    else:
        data_root = Path(
            os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")
        )
    user_data_dir = data_root / APP_NAME

    _exe_path = Path(sys.executable).resolve()
    in_appimage = bool(os.environ.get("APPIMAGE")) or str(_exe_path).startswith("/tmp/.mount_")
    in_macos_bundle = _exe_path.parent.name == "MacOS" and _exe_path.parent.parent.name == "Contents"
    if not in_appimage and not in_macos_bundle:
        exe_dir = _exe_path.parent
        if (exe_dir / "market.db").is_file() and _is_writable_dir(exe_dir):
            return exe_dir

    user_data_dir.mkdir(parents=True, exist_ok=True)
    return user_data_dir


BASE_DIR = _resolve_base_dir()

DB_PATH = BASE_DIR / "market.db"
IMAGES_DIR = BASE_DIR / "images"
LEGACY_IMAGES_DIR = BASE_DIR / "product_images"
SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
DEFAULT_CATEGORIES = [
    "General",
    "Beverages",
    "Food & Dry Goods",
    "Fresh Produce",
    "Cleaning & Supplies",
    "Packaging",
]


THEMES = {
    "dark": {
        "bg": "#0f172a",
        "surface": "#1e293b",
        "surface_hover": "#243247",
        "input_bg": "#0f172a",
        "border": "#334155",
        "border_hover": "#475569",
        "text": "#f8fafc",
        "text_secondary": "#cbd5e1",
        "text_muted": "#94a3b8",
        "placeholder_bg": "#0f172a",
        "placeholder_fg": "#64748b",
        "accent": "#6366f1",
        "accent_hover": "#4f46e5",
        "accent_pressed": "#4338ca",
        "badge_bg": "rgba(99, 102, 241, 0.16)",
        "badge_fg": "#a5b4fc",
        "badge_border": "rgba(99, 102, 241, 0.32)",
        "warn_fg": "#fbbf24",
        "warn_bg": "rgba(251, 191, 36, 0.14)",
        "warn_border": "rgba(251, 191, 36, 0.35)",
        "success": "#10b981",
        "success_hover": "#059669",
        "success_pressed": "#047857",
        "danger": "#fb7185",
        "danger_bg": "rgba(244, 63, 94, 0.14)",
        "danger_border": "rgba(244, 63, 94, 0.35)",
        "danger_hover": "#e11d48",
        "edit_fg": "#93c5fd",
        "edit_bg": "rgba(59, 130, 246, 0.14)",
        "edit_border": "rgba(59, 130, 246, 0.35)",
        "edit_hover": "#2563eb",
        "banner_err_fg": "#fda4af",
        "banner_err_bg": "rgba(244, 63, 94, 0.14)",
        "banner_err_border": "rgba(244, 63, 94, 0.4)",
        "banner_ok_fg": "#6ee7b7",
        "banner_ok_bg": "rgba(16, 185, 129, 0.15)",
        "banner_ok_border": "rgba(16, 185, 129, 0.45)",
        "scroll_handle": "#475569",
    },
    "light": {
        "bg": "#f1f5f9",
        "surface": "#ffffff",
        "surface_hover": "#f8fafc",
        "input_bg": "#f8fafc",
        "border": "#cbd5e1",
        "border_hover": "#94a3b8",
        "text": "#0f172a",
        "text_secondary": "#334155",
        "text_muted": "#64748b",
        "placeholder_bg": "#e2e8f0",
        "placeholder_fg": "#64748b",
        "accent": "#4f46e5",
        "accent_hover": "#4338ca",
        "accent_pressed": "#3730a3",
        "badge_bg": "#eef2ff",
        "badge_fg": "#4338ca",
        "badge_border": "#c7d2fe",
        "warn_fg": "#d97706",
        "warn_bg": "rgba(217, 119, 6, 0.10)",
        "warn_border": "rgba(217, 119, 6, 0.30)",
        "success": "#059669",
        "success_hover": "#047857",
        "success_pressed": "#065f46",
        "danger": "#e11d48",
        "danger_bg": "rgba(225, 29, 72, 0.08)",
        "danger_border": "rgba(225, 29, 72, 0.25)",
        "danger_hover": "#e11d48",
        "edit_fg": "#2563eb",
        "edit_bg": "rgba(37, 99, 235, 0.08)",
        "edit_border": "rgba(37, 99, 235, 0.25)",
        "edit_hover": "#2563eb",
        "banner_err_fg": "#be123c",
        "banner_err_bg": "#ffe4e6",
        "banner_err_border": "#fda4af",
        "banner_ok_fg": "#047857",
        "banner_ok_bg": "#d1fae5",
        "banner_ok_border": "#6ee7b7",
        "scroll_handle": "#94a3b8",
    },
}


def build_stylesheet(theme_name="dark"):
    t = THEMES.get(theme_name, THEMES["dark"])
    return f"""
QWidget {{
    background-color: {t["bg"]};
    color: {t["text"]};
    font-family: "Segoe UI", "SF Pro Text", "Helvetica Neue", "Ubuntu", "Cantarell", sans-serif;
    font-size: 14px;
}}

QFrame#Card {{
    background-color: {t["surface"]};
    border: 1px solid {t["border"]};
    border-radius: 16px;
}}

QFrame#HeaderBar {{
    background-color: {t["surface"]};
    border-bottom: 1px solid {t["border"]};
}}

QFrame#StatCard {{
    background-color: {t["surface"]};
    border: 1px solid {t["border"]};
    border-radius: 12px;
}}

QFrame#ProductRow, QFrame#ProductCard, QFrame#CategoryCard {{
    background-color: {t["surface"]};
    border: 1px solid {t["border"]};
    border-radius: 14px;
}}

QFrame#ProductRow:hover, QFrame#ProductCard:hover, QFrame#CategoryCard:hover {{
    border: 1px solid {t["border_hover"]};
    background-color: {t["surface_hover"]};
}}

QFrame#HistoryItem {{
    background-color: {t["input_bg"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
}}

QFrame#EmptyCard {{
    background-color: {t["surface"]};
    border: 1px dashed {t["border"]};
    border-radius: 16px;
}}

QLabel#Title {{
    font-size: 24px;
    font-weight: 700;
    color: {t["text"]};
    background: transparent;
}}

QLabel#Subtitle {{
    font-size: 13px;
    color: {t["text_muted"]};
    background: transparent;
}}

QLabel#FieldLabel {{
    font-size: 12px;
    font-weight: 600;
    color: {t["text_secondary"]};
    background: transparent;
}}

QLabel#ProductName {{
    font-size: 15px;
    font-weight: 600;
    color: {t["text"]};
    background: transparent;
}}

QLabel#CategoryBadge {{
    background-color: {t["badge_bg"]};
    color: {t["badge_fg"]};
    border: 1px solid {t["badge_border"]};
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}}

QLabel#QtyLabel {{
    font-size: 14px;
    font-weight: 700;
    color: {t["text"]};
    background: transparent;
    padding: 0px 4px;
}}

QFrame#QtyStepper {{
    background: transparent;
    border: none;
}}

QLabel#PriceTag {{
    font-size: 12px;
    color: {t["text_muted"]};
    background: transparent;
}}

QLabel#StatValue {{
    font-size: 19px;
    font-weight: 700;
    color: {t["text"]};
    background: transparent;
}}

QLabel#StatValueWarn {{
    font-size: 19px;
    font-weight: 700;
    color: {t["warn_fg"]};
    background: transparent;
}}

QLabel#StatValueGreen {{
    font-size: 19px;
    font-weight: 700;
    color: {t["success"]};
    background: transparent;
}}

QLabel#StatValueRed {{
    font-size: 19px;
    font-weight: 700;
    color: {t["danger"]};
    background: transparent;
}}

QLabel#StatLabel {{
    font-size: 12px;
    color: {t["text_muted"]};
    background: transparent;
}}

QLabel#PhotoDrop {{
    background-color: {t["input_bg"]};
    border: 2px dashed {t["border_hover"]};
    border-radius: 12px;
    color: {t["text_muted"]};
    font-size: 12px;
    padding: 6px;
}}

QLabel#PhotoDrop[dragActive="true"] {{
    border: 2px dashed {t["accent"]};
    color: {t["accent"]};
}}

QLineEdit {{
    background-color: {t["input_bg"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
    padding: 9px 13px;
    color: {t["text"]};
    font-size: 14px;
    selection-background-color: {t["accent"]};
}}

QLineEdit:focus {{
    border: 1px solid {t["accent"]};
}}

QComboBox {{
    background-color: {t["input_bg"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
    padding: 8px 34px 8px 13px;
    color: {t["text"]};
    font-size: 14px;
}}

QComboBox:hover {{
    border: 1px solid {t["border_hover"]};
}}

QComboBox:focus {{
    border: 1px solid {t["accent"]};
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 30px;
    border: none;
    border-left: 1px solid {t["border"]};
    border-top-right-radius: 10px;
    border-bottom-right-radius: 10px;
}}

QComboBox::down-arrow {{
    image: none;
    width: 0px;
    height: 0px;
    border: none;
}}

QComboBoxPrivateContainer {{
    background-color: transparent;
    border: none;
    margin: 0px;
    padding: 0px;
}}

QComboBox QAbstractItemView, QListView#ComboPopupView {{
    background-color: {t["surface"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
    padding: 4px;
    selection-background-color: {t["accent"]};
    selection-color: #ffffff;
    outline: none;
}}

QComboBox QAbstractItemView::item, QListView#ComboPopupView::item {{
    padding: 7px 12px;
    border-radius: 6px;
    min-height: 24px;
}}

QComboBox QAbstractItemView::item:selected, QListView#ComboPopupView::item:selected {{
    background-color: {t["accent"]};
    color: #ffffff;
}}

QTabWidget::pane {{
    border: 1px solid {t["border"]};
    border-radius: 12px;
    background-color: {t["surface"]};
    padding: 18px;
    top: -1px;
}}

QWidget#TabPage {{
    background-color: {t["surface"]};
}}

QTabBar::tab {{
    background-color: {t["bg"]};
    color: {t["text_muted"]};
    border: 1px solid {t["border"]};
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 9px 20px;
    margin-right: 6px;
    font-weight: 600;
    font-size: 13px;
}}

QTabBar::tab:hover {{
    color: {t["text"]};
    background-color: {t["surface_hover"]};
}}

QTabBar::tab:selected {{
    background-color: {t["surface"]};
    color: {t["text"]};
    border-bottom: 1px solid {t["surface"]};
}}

QPushButton#PrimaryButton {{
    background-color: {t["accent"]};
    color: #ffffff;
    border: none;
    border-radius: 10px;
    padding: 10px 18px;
    font-size: 14px;
    font-weight: 600;
}}

QPushButton#PrimaryButton:hover {{
    background-color: {t["accent_hover"]};
}}

QPushButton#PrimaryButton:pressed {{
    background-color: {t["accent_pressed"]};
}}

QPushButton#SuccessButton {{
    background-color: {t["success"]};
    color: #ffffff;
    border: none;
    border-radius: 10px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: 600;
}}

QPushButton#SuccessButton:hover {{
    background-color: {t["success_hover"]};
}}

QPushButton#SuccessButton:pressed {{
    background-color: {t["success_pressed"]};
}}

QCheckBox {{
    color: {t["text_secondary"]};
    font-size: 13px;
    font-weight: 500;
    spacing: 8px;
    background: transparent;
}}

QCheckBox::indicator {{
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1.5px solid {t["border_hover"]};
    background-color: {t["input_bg"]};
}}

QCheckBox::indicator:hover {{
    border: 1.5px solid {t["accent"]};
}}

QCheckBox::indicator:checked {{
    background-color: {t["accent"]};
    border: 1.5px solid {t["accent"]};
}}

QPushButton#SecondaryButton {{
    background-color: transparent;
    color: {t["text_secondary"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: 600;
}}

QPushButton#SecondaryButton:hover {{
    background-color: {t["surface_hover"]};
    border: 1px solid {t["border_hover"]};
    color: {t["text"]};
}}

QPushButton#AvatarButton {{
    background-color: {t["accent"]};
    color: #ffffff;
    border: 2px solid {t["border"]};
    border-radius: 20px;
    min-width: 40px;
    max-width: 40px;
    min-height: 40px;
    max-height: 40px;
    font-size: 15px;
    font-weight: 700;
    padding: 0px;
}}

QPushButton#AvatarButton:hover {{
    border: 2px solid {t["accent"]};
}}

QPushButton#QtyButton {{
    background-color: {t["input_bg"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    font-size: 16px;
    font-weight: 700;
    min-width: 30px;
    max-width: 30px;
    min-height: 30px;
    max-height: 30px;
    padding: 0px;
}}

QPushButton#QtyButton:hover {{
    background-color: {t["surface_hover"]};
    border: 1px solid {t["border_hover"]};
}}

QPushButton#EditButton {{
    background-color: {t["edit_bg"]};
    color: {t["edit_fg"]};
    border: 1px solid {t["edit_border"]};
    border-radius: 8px;
    font-size: 14px;
    min-width: 32px;
    max-width: 32px;
    min-height: 30px;
    max-height: 30px;
    padding: 0px;
}}

QPushButton#EditButton:hover {{
    background-color: {t["edit_hover"]};
    border: 1px solid {t["edit_hover"]};
    color: #ffffff;
}}

QPushButton#TrashButton {{
    background-color: {t["danger_bg"]};
    color: {t["danger"]};
    border: 1px solid {t["danger_border"]};
    border-radius: 8px;
    font-size: 14px;
    min-width: 32px;
    max-width: 32px;
    min-height: 30px;
    max-height: 30px;
    padding: 0px;
}}

QPushButton#TrashButton:hover {{
    background-color: {t["danger_hover"]};
    border: 1px solid {t["danger_hover"]};
    color: #ffffff;
}}

QPushButton#ViewToggle {{
    background-color: {t["surface"]};
    color: {t["text_muted"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton#ViewToggle:hover {{
    color: {t["text"]};
    border: 1px solid {t["border_hover"]};
}}

QPushButton#ViewToggle[active="true"] {{
    background-color: {t["accent"]};
    color: #ffffff;
    border: 1px solid {t["accent"]};
}}

QPushButton#NavTab {{
    background-color: transparent;
    color: {t["text_muted"]};
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 7px 14px;
    font-size: 13px;
    font-weight: 600;
}}

QPushButton#NavTab:hover {{
    color: {t["text"]};
    background-color: {t["surface_hover"]};
}}

QPushButton#NavTab[active="true"] {{
    background-color: {t["badge_bg"]};
    color: {t["badge_fg"]};
    border: 1px solid {t["badge_border"]};
}}

QPushButton#AddProductToolbarBtn {{
    background-color: {t["success"]};
    color: #ffffff;
    border: none;
    border-radius: 10px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: 700;
}}

QPushButton#AddProductToolbarBtn:hover {{
    background-color: {t["success_hover"]};
}}

QPushButton#AddProductToolbarBtn:pressed {{
    background-color: {t["success_pressed"]};
}}

QPushButton#InfoButton {{
    background-color: {t["badge_bg"]};
    color: {t["badge_fg"]};
    border: 1px solid {t["badge_border"]};
    border-radius: 8px;
    font-size: 14px;
    font-weight: 700;
    min-width: 32px;
    max-width: 32px;
    min-height: 30px;
    max-height: 30px;
    padding: 0px;
}}

QPushButton#InfoButton:hover {{
    background-color: {t["accent"]};
    border: 1px solid {t["accent"]};
    color: #ffffff;
}}

QPushButton#MenuDotsButton {{
    background-color: transparent;
    color: {t["text_muted"]};
    border: 1px solid transparent;
    border-radius: 8px;
    font-size: 18px;
    font-weight: 700;
    min-width: 30px;
    max-width: 30px;
    min-height: 30px;
    max-height: 30px;
    padding: 0px;
}}

QPushButton#MenuDotsButton:hover {{
    background-color: {t["input_bg"]};
    border: 1px solid {t["border"]};
    color: {t["text"]};
}}

QMenu {{
    background-color: {t["surface"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
    padding: 6px;
}}

QMenu::item {{
    padding: 8px 18px;
    border-radius: 6px;
}}

QMenu::item:selected {{
    background-color: {t["accent"]};
    color: #ffffff;
}}

QMenu::item:disabled {{
    color: {t["text_muted"]};
    font-weight: 600;
}}

QMenu::separator {{
    height: 1px;
    background: {t["border"]};
    margin: 4px 8px;
}}

QScrollArea {{
    border: none;
    background-color: transparent;
}}

QScrollBar:vertical {{
    background: {t["bg"]};
    width: 8px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical {{
    background: {t["scroll_handle"]};
    border-radius: 4px;
    min-height: 24px;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QPushButton#NotificationButton {{
    background-color: {t["input_bg"]};
    border: 1px solid {t["border"]};
    border-radius: 20px;
    min-width: 40px;
    max-width: 40px;
    min-height: 40px;
    max-height: 40px;
    padding: 0px;
}}

QPushButton#NotificationButton:hover {{
    background-color: {t["surface_hover"]};
    border: 1px solid {t["accent"]};
}}

QFrame#NotificationPopover {{
    background-color: {t["surface"]};
    border: 1px solid {t["border"]};
    border-radius: 14px;
}}

QFrame#NotificationDivider {{
    background-color: {t["border"]};
    max-height: 1px;
    min-height: 1px;
}}

QFrame#NotificationItem {{
    background-color: {t["input_bg"]};
    border: 1px solid {t["border"]};
    border-radius: 12px;
}}

QFrame#NotificationItem:hover {{
    border: 1px solid {t["border_hover"]};
    background-color: {t["surface_hover"]};
}}

QFrame#NotificationItemUpdate {{
    background-color: {t["badge_bg"]};
    border: 1px solid {t["badge_border"]};
    border-radius: 12px;
}}

QFrame#NotificationItemWarn {{
    background-color: {t["input_bg"]};
    border: 1px solid {t["warn_border"]};
    border-radius: 12px;
}}

QFrame#NotificationItemWarn:hover {{
    background-color: {t["surface_hover"]};
}}

QFrame#NotificationItemDanger {{
    background-color: {t["input_bg"]};
    border: 1px solid {t["danger_border"]};
    border-radius: 12px;
}}

QFrame#NotificationItemDanger:hover {{
    background-color: {t["surface_hover"]};
}}

QLabel#NotifBadgeUpdate {{
    background-color: {t["accent"]};
    color: #ffffff;
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 10px;
    font-weight: 700;
}}

QLabel#NotifBadgeWarn {{
    background-color: {t["warn_bg"]};
    color: {t["warn_fg"]};
    border: 1px solid {t["warn_border"]};
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 10px;
    font-weight: 700;
}}

QLabel#NotifBadgeDanger {{
    background-color: {t["danger_bg"]};
    color: {t["danger"]};
    border: 1px solid {t["danger_border"]};
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 10px;
    font-weight: 700;
}}

QPushButton#SmallPrimaryButton {{
    background-color: {t["accent"]};
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton#SmallPrimaryButton:hover {{
    background-color: {t["accent_hover"]};
}}

QPushButton#SmallPrimaryButton:disabled {{
    background-color: {t["border"]};
    color: {t["text_muted"]};
}}

QPushButton#SmallSecondaryButton {{
    background-color: transparent;
    color: {t["text_secondary"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton#SmallSecondaryButton:hover {{
    background-color: {t["surface_hover"]};
    border: 1px solid {t["border_hover"]};
    color: {t["text"]};
}}

QPushButton#LinkButton {{
    background-color: transparent;
    color: {t["accent"]};
    border: none;
    padding: 2px 4px;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton#LinkButton:hover {{
    color: {t["accent_hover"]};
    text-decoration: underline;
}}

QFrame#InAppToast {{
    background-color: {t["surface"]};
    border: 1px solid {t["accent"]};
    border-radius: 14px;
}}

QFrame#InAppToast[kind="warn"] {{
    border: 1px solid {t["warn_fg"]};
}}

QFrame#InAppToast[kind="danger"] {{
    border: 1px solid {t["danger"]};
}}

QPushButton#ToastCloseBtn {{
    background-color: transparent;
    color: {t["text_muted"]};
    border: none;
    border-radius: 6px;
    font-size: 16px;
    font-weight: 700;
    min-width: 24px;
    max-width: 24px;
    min-height: 24px;
    max-height: 24px;
    padding: 0px;
}}

QPushButton#ToastCloseBtn:hover {{
    background-color: {t["input_bg"]};
    color: {t["text"]};
}}

QTextEdit#ReleaseNotesBox {{
    background-color: {t["input_bg"]};
    color: {t["text_secondary"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
    padding: 10px;
    font-size: 13px;
}}

QProgressBar {{
    background-color: {t["input_bg"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    text-align: center;
    color: {t["text"]};
    font-size: 12px;
    font-weight: 600;
    min-height: 20px;
}}

QProgressBar::chunk {{
    background-color: {t["accent"]};
    border-radius: 7px;
}}
"""


def get_banner_style(kind, theme_name="dark"):
    t = THEMES.get(theme_name, THEMES["dark"])
    if kind == "success":
        return (
            f"color: {t['banner_ok_fg']}; "
            f"background-color: {t['banner_ok_bg']}; "
            f"border: 1px solid {t['banner_ok_border']}; "
            "border-radius: 10px; padding: 10px 14px; font-size: 13px; font-weight: 500;"
        )
    return (
        f"color: {t['banner_err_fg']}; "
        f"background-color: {t['banner_err_bg']}; "
        f"border: 1px solid {t['banner_err_border']}; "
        "border-radius: 10px; padding: 10px 14px; font-size: 13px; font-weight: 500;"
    )


def get_pictures_dir():
    pic_dir = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.PicturesLocation
    )
    if pic_dir and Path(pic_dir).exists():
        return pic_dir
    return str(Path.home())


def format_quantity(quantity, unit):
    qty_val = round(float(quantity), 2)
    num_str = str(int(qty_val)) if qty_val.is_integer() else f"{qty_val:g}"
    return f"{num_str} {unit}"


def format_money(amount):
    val = round(float(amount), 2)
    if val < 0:
        return f"-${abs(val):,.2f}"
    return f"${val:,.2f}"


def now_timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def is_low_stock(product):
    if product["unit"] == "kg":
        return product["quantity"] <= 15.0
    return product["quantity"] <= 10.0


def resolve_app_path(path_str):
    """Resolves a stored relative path (e.g. 'images/x.png') or external path cross-platform."""
    if not path_str:
        return None
    normalized = str(path_str).replace("\\", "/")
    p = Path(normalized)
    if not p.is_absolute():
        return (BASE_DIR / p).resolve()
    if p.is_file():
        return p.resolve()
    # Fallback: if DB had an absolute path from another OS/machine, check local images/
    candidate = IMAGES_DIR / p.name
    if candidate.is_file():
        return candidate.resolve()
    return p


def save_image_copy(source_path):
    """Copies an image into BASE_DIR/images and returns a portable relative path 'images/<name>'."""
    src = resolve_app_path(source_path)
    if not src or not src.is_file():
        return None
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    # If it's already inside IMAGES_DIR, keep its portable relative path
    try:
        if src.resolve().parent == IMAGES_DIR.resolve():
            return f"images/{src.name}"
    except OSError:
        pass
    ext = src.suffix.lower() if src.suffix else ".png"
    dest = IMAGES_DIR / f"{uuid.uuid4().hex}{ext}"
    shutil.copy2(src, dest)
    return f"images/{dest.name}"


def migrate_legacy_images(db):
    """Moves any old product_images/ files into images/ and normalizes DB paths to 'images/<name>'."""
    if LEGACY_IMAGES_DIR.is_dir():
        IMAGES_DIR.mkdir(parents=True, exist_ok=True)
        for item in list(LEGACY_IMAGES_DIR.iterdir()):
            if item.is_file():
                dest = IMAGES_DIR / item.name
                if not dest.exists():
                    shutil.move(str(item), str(dest))
                else:
                    item.unlink(missing_ok=True)
        try:
            LEGACY_IMAGES_DIR.rmdir()
        except OSError:
            pass
    db.normalize_image_paths()


def cleanup_unused_images(db):
    """Automatically deletes orphaned image files in images/ that are no longer referenced."""
    if not IMAGES_DIR.is_dir():
        return
    used = set()
    for p in db.get_used_image_paths():
        resolved = resolve_app_path(p)
        if resolved:
            used.add(resolved.resolve())
    for file_path in list(IMAGES_DIR.iterdir()):
        if file_path.is_file():
            try:
                if file_path.resolve() not in used:
                    file_path.unlink(missing_ok=True)
            except OSError:
                pass


def make_rounded_pixmap(image_path, width, height, radius=10, theme_name="dark", fallback_text="IMG"):
    t = THEMES.get(theme_name, THEMES["dark"])
    target = QPixmap(width, height)
    target.fill(Qt.GlobalColor.transparent)

    painter = QPainter(target)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, width, height), radius, radius)
    painter.setClipPath(clip)

    resolved_path = resolve_app_path(image_path)
    if resolved_path and resolved_path.is_file():
        src = QPixmap(str(resolved_path))
        if not src.isNull():
            scaled = src.scaled(
                width,
                height,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = (scaled.width() - width) // 2
            y = (scaled.height() - height) // 2
            painter.drawPixmap(0, 0, scaled, x, y, width, height)
            painter.end()
            return target

    painter.fillRect(0, 0, width, height, QColor(t["placeholder_bg"]))
    painter.setPen(QColor(t["placeholder_fg"]))
    font = QFont()
    font.setPointSize(max(9, min(width, height) // 5))
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(QRectF(0, 0, width, height), Qt.AlignmentFlag.AlignCenter, fallback_text)
    painter.end()
    return target


class StyledComboBox(QComboBox):
    """QComboBox with a crisp vector down-chevron and clean solid rounded popup."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._style_popup()

    def _style_popup(self):
        view = self.view()
        view.setObjectName("ComboPopupView")
        popup = view.window()
        popup.setWindowFlags(
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        popup.setStyleSheet("QComboBoxPrivateContainer { background: transparent; border: none; }")

    def showPopup(self):
        self._style_popup()
        super().showPopup()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(self.palette().text().color(), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)

        cx = self.width() - 15.0
        cy = self.height() / 2.0 + 1.0
        path = QPainterPath()
        path.moveTo(QPointF(cx - 4.5, cy - 2.5))
        path.lineTo(QPointF(cx, cy + 2.5))
        path.lineTo(QPointF(cx + 4.5, cy - 2.5))
        painter.drawPath(path)
        painter.end()


class StyledCheckBox(QCheckBox):
    """QCheckBox with a crisp vector checkmark rendered when checked."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.isChecked():
            return
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        rect = self.style().subElementRect(
            QStyle.SubElement.SE_CheckBoxIndicator, opt, self
        )
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor("#ffffff"), 2.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)

        cx = rect.center().x()
        cy = rect.center().y()
        path = QPainterPath()
        path.moveTo(QPointF(cx - 4.0, cy + 0.2))
        path.lineTo(QPointF(cx - 1.2, cy + 3.2))
        path.lineTo(QPointF(cx + 4.4, cy - 3.0))
        painter.drawPath(path)
        painter.end()


class PhotoDropArea(QLabel):
    """Drag-and-drop or click-to-browse photo box with immediate preview."""

    def __init__(self, on_file_selected, on_browse_clicked):
        super().__init__("Drag & drop photo here\nor click to browse")
        self.on_file_selected = on_file_selected
        self.on_browse_clicked = on_browse_clicked
        self.setObjectName("PhotoDrop")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(114)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.on_browse_clicked()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setProperty("dragActive", True)
            self.style().unpolish(self)
            self.style().polish(self)
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self.setProperty("dragActive", False)
        self.style().unpolish(self)
        self.style().polish(self)

    def dropEvent(self, event):
        self.setProperty("dragActive", False)
        self.style().unpolish(self)
        self.style().polish(self)
        urls = event.mimeData().urls()
        if urls:
            local_file = urls[0].toLocalFile()
            if local_file:
                self.on_file_selected(local_file)
