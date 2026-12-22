"""Оформление File Organizer: палитра, шрифты и кнопка с читаемым disabled-состоянием."""

import os
import sys

import customtkinter as ctk

# Палитра в духе бренда: бумага, белый лист, чернила и кобальтовый акцент.
PAPER = "#F2F3EE"
SHEET = "#FFFFFF"
INK = "#101B2D"
INK_2 = "#4C5872"
LINE = "#D5DAE2"
LINE_STRONG = "#B9C2D2"
COBALT = "#1E3FFF"
COBALT_HOVER = "#1733D9"
COBALT_SOFT = "#E6E9FF"
ON_INK = "#F2F3EE"
ON_INK_2 = "#B9C4D8"

FIELD = "#F7F8F4"  # мягкая подложка поля предпросмотра
MUTED = "#6B768C"  # placeholder и подписи
DANGER = "#B3261E"  # ошибки в предпросмотре
DISABLED_FG = "#E9ECF1"
DISABLED_BORDER = "#DDE2E9"
SCROLLBAR = "#C7CED9"
SCROLLBAR_HOVER = "#A9B4C6"

# Роли шрифтов: (файл в assets/fonts, семейство, системная замена).
FONT_ROLES = {
    "display": ("Unbounded-Variable.ttf", "Unbounded", "Segoe UI"),
    "body": ("GolosText-Variable.ttf", "Golos Text", "Segoe UI"),
    "mono": ("JetBrainsMono-Variable.ttf", "JetBrains Mono", "Consolas"),
}

BUTTON_STYLES = {
    "primary": {
        "fg_color": COBALT,
        "hover_color": COBALT_HOVER,
        "border_color": COBALT,
        "text_color": "#FFFFFF",
        "disabled_fg": DISABLED_FG,
        "disabled_hover": DISABLED_FG,
        "disabled_border": DISABLED_BORDER,
        "disabled_text": MUTED,
    },
    "ink": {
        "fg_color": INK,
        "hover_color": "#22314E",
        "border_color": INK,
        "text_color": ON_INK,
        "disabled_fg": DISABLED_FG,
        "disabled_hover": DISABLED_FG,
        "disabled_border": DISABLED_BORDER,
        "disabled_text": MUTED,
    },
    "secondary": {
        "fg_color": SHEET,
        "hover_color": "#EEF1F7",
        "border_color": LINE_STRONG,
        "text_color": INK,
        "disabled_fg": DISABLED_FG,
        "disabled_hover": DISABLED_FG,
        "disabled_border": DISABLED_BORDER,
        "disabled_text": MUTED,
    },
    "quiet": {
        "fg_color": SHEET,
        "hover_color": "#F3F4F0",
        "border_color": LINE_STRONG,
        "text_color": INK,
        "disabled_fg": DISABLED_FG,
        "disabled_hover": DISABLED_FG,
        "disabled_border": DISABLED_BORDER,
        "disabled_text": MUTED,
    },
    "ghost": {
        "fg_color": "transparent",
        "hover_color": COBALT_SOFT,
        "border_color": SHEET,
        "text_color": COBALT,
        "disabled_fg": "transparent",
        "disabled_hover": SHEET,
        "disabled_border": SHEET,
        "disabled_text": MUTED,
    },
}

_loaded_families = None


def _assets_dir():
    """Папка assets и в исходниках, и внутри собранного PyInstaller .exe."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, "assets")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")


def load_fonts(fonts_dir=None):
    """Подключить шрифты из assets/fonts и вернуть семейства по ролям.

    Если файл не нашёлся или не загрузился, роль получает системную замену:
    окно всё равно откроется, просто другим шрифтом.
    """
    global _loaded_families
    if fonts_dir is None and _loaded_families is not None:
        return dict(_loaded_families)

    directory = fonts_dir or os.path.join(_assets_dir(), "fonts")
    families = {}
    for role, (filename, family, fallback) in FONT_ROLES.items():
        path = os.path.join(directory, filename)
        loaded = False
        if os.path.isfile(path):
            try:
                loaded = bool(ctk.FontManager.load_font(path))
            except Exception:  # noqa: BLE001 - проблема со шрифтом не должна ронять окно
                loaded = False
        families[role] = family if loaded else fallback

    if fonts_dir is None:
        _loaded_families = dict(families)
    return families


class PaperButton(ctk.CTkButton):
    """Кнопка с собственными цветами для обычного и недоступного состояния.

    Штатная CTkButton в disabled меняет только цвет текста, оставляя яркую
    заливку. Здесь состояние подменяет всю палитру, чтобы выключенная кнопка
    выглядела спокойно и читалась.
    """

    def __init__(self, master, style="secondary", state="normal", **kwargs):
        self._style = BUTTON_STYLES[style]
        self._apply_state(state, kwargs)
        super().__init__(master, state=state, **kwargs)

    def _apply_state(self, state, target):
        style = self._style
        disabled = state == "disabled"
        target["fg_color"] = style["disabled_fg"] if disabled else style["fg_color"]
        target["hover_color"] = style["disabled_hover"] if disabled else style["hover_color"]
        target["border_color"] = style["disabled_border"] if disabled else style["border_color"]
        target["text_color"] = style["disabled_text"] if disabled else style["text_color"]
        target["text_color_disabled"] = style["disabled_text"]

    def configure(self, require_redraw=False, **kwargs):
        if "state" in kwargs:
            self._apply_state(kwargs["state"], kwargs)
        super().configure(require_redraw=require_redraw, **kwargs)
