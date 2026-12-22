import ctypes
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

import config
from core.history import clear_history, load_history, save_history
from core.organizer import SortResult, apply_plan, plan_sort, undo_sort
from core.paths import expand_path
from ui import theme


# Сколько строк предпросмотра показывать в окне, чтобы не подвесить интерфейс.
PREVIEW_LIMIT = 500

SUBTITLE = "Порядок в папке за пару кликов"
PATH_HINT = "Путь можно вставить вручную, Enter — предпросмотр"
PREVIEW_HINT = "файл → категория"
STATUS_HINT = "Сортируются только файлы в корне папки"
PREVIEW_PLACEHOLDER = "Предпросмотр появится здесь."


def _capped_preview(lines):
    """Показать первые строки и сообщить, сколько скрыто."""
    if len(lines) <= PREVIEW_LIMIT:
        return "\n".join(lines)
    hidden = len(lines) - PREVIEW_LIMIT
    return "\n".join(lines[:PREVIEW_LIMIT]) + f"\n... и ещё {hidden} файл(ов)"


def path_buttons_state(folder):
    """Состояние кнопок по содержимому поля пути.

    Путь можно не только выбрать в диалоге, но и ввести руками — тогда кнопки
    должны включаться так же.
    """
    return "normal" if folder.strip() else "disabled"


def folder_error(folder):
    """Почему путь не годится для работы, или None, если всё в порядке."""
    if not folder:
        return "Сначала выберите папку."
    if os.path.isfile(folder):
        return "Это файл, а не папка."
    if not os.path.isdir(folder):
        return "Папка не найдена."
    return None


def _hairline(master):
    """Тонкая разделительная линия в один пиксель.

    CTkFrame высотой 1 px не прорисовывается движком CustomTkinter, поэтому
    берём обычный tk.Frame: он рисует ровную линию без сглаживания.
    """
    return tk.Frame(master, height=1, bg=theme.LINE, bd=0, highlightthickness=0)


def _prefer_light_titlebar(window):
    """Попросить Windows нарисовать светлый заголовок под бумажный фон окна."""
    if sys.platform != "win32":
        return
    try:
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        if not hwnd:
            return
        dwm = ctypes.windll.dwmapi
        light = ctypes.c_int(0)  # DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(light), ctypes.sizeof(light))
        # Цвета заголовка (Windows 11): COLORREF = 0x00BBGGRR.
        caption = ctypes.c_int(0x00EEF3F2)  # theme.PAPER #F2F3EE
        text = ctypes.c_int(0x002D1B10)  # theme.INK #101B2D
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption), ctypes.sizeof(caption))
        dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(text), ctypes.sizeof(text))
    except Exception:  # noqa: BLE001 - на старых Windows останется системный заголовок
        return


class App(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode(config.APPEARANCE_MODE)
        ctk.set_default_color_theme(config.COLOR_THEME)
        super().__init__()
        self.title(f"{config.APP_NAME} {config.VERSION}")
        self.geometry(config.WINDOW_SIZE)
        self.minsize(860, 600)
        self.configure(fg_color=theme.PAPER)
        self._families = theme.load_fonts()

        # Отмена доступна и после перезапуска: история последней сортировки хранится на диске.
        saved_pairs = load_history()
        self.last_result = SortResult.from_paths(saved_pairs) if saved_pairs else None
        # Долгая сортировка идёт в отдельном потоке, прогресс передаётся через очередь.
        self._progress_queue = queue.Queue()
        self._build()
        self.update_idletasks()
        _prefer_light_titlebar(self)

    def _build(self):
        self._fonts = {
            "brand": ctk.CTkFont(family=self._families["display"], size=28, weight="bold"),
            "subtitle": ctk.CTkFont(family=self._families["body"], size=15),
            "section": ctk.CTkFont(family=self._families["body"], size=13, weight="bold"),
            "hint": ctk.CTkFont(family=self._families["body"], size=12),
            "button": ctk.CTkFont(family=self._families["body"], size=14, weight="bold"),
            "entry": ctk.CTkFont(family=self._families["body"], size=14),
            "mono": ctk.CTkFont(family=self._families["mono"], size=12),
            "mono_bold": ctk.CTkFont(family=self._families["mono"], size=13, weight="bold"),
            "mono_small": ctk.CTkFont(family=self._families["mono"], size=11),
        }
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        self._build_header()
        self._build_controls()
        self._build_preview()
        self._build_status()

    def _build_header(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=36, pady=(24, 14))
        header.grid_columnconfigure(0, weight=1)

        brand = ctk.CTkFrame(header, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="w")
        self.label = ctk.CTkLabel(
            brand,
            text=config.APP_NAME,
            font=self._fonts["brand"],
            text_color=theme.INK,
        )
        self.label.pack(side="left")
        # Точка после названия — фирменный кобальтовый акцент, как в портфолио.
        self._brand_dot = ctk.CTkLabel(
            brand,
            text=".",
            font=self._fonts["brand"],
            text_color=theme.COBALT,
        )
        self._brand_dot.pack(side="left")

        self._subtitle = ctk.CTkLabel(
            header,
            text=SUBTITLE,
            font=self._fonts["subtitle"],
            text_color=theme.INK_2,
        )
        self._subtitle.grid(row=1, column=0, sticky="w", pady=(2, 0))

        self._version = ctk.CTkLabel(
            header,
            text=f"v{config.VERSION}",
            font=self._fonts["mono_small"],
            text_color=theme.INK_2,
            fg_color=theme.SHEET,
            corner_radius=8,
            border_width=1,
            border_color=theme.LINE,
            width=64,
            height=26,
        )
        self._version.grid(row=0, column=1, sticky="ne", pady=(8, 0))

        divider = _hairline(self)
        divider.grid(row=1, column=0, sticky="ew", padx=36)

    def _build_controls(self):
        panel = ctk.CTkFrame(
            self,
            fg_color=theme.SHEET,
            corner_radius=16,
            border_width=1,
            border_color=theme.LINE,
        )
        panel.grid(row=2, column=0, sticky="ew", padx=36, pady=(18, 0))
        panel.grid_columnconfigure(0, weight=1)

        heading = ctk.CTkFrame(panel, fg_color="transparent")
        heading.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))
        heading.grid_columnconfigure(0, weight=1)
        self._folder_title = ctk.CTkLabel(
            heading,
            text="Папка",
            font=self._fonts["section"],
            text_color=theme.INK,
            anchor="w",
        )
        self._folder_title.grid(row=0, column=0, sticky="w")
        self._path_hint = ctk.CTkLabel(
            heading,
            text=PATH_HINT,
            font=self._fonts["hint"],
            text_color=theme.INK_2,
            anchor="e",
        )
        self._path_hint.grid(row=0, column=1, sticky="e")

        path_row = ctk.CTkFrame(panel, fg_color="transparent")
        path_row.grid(row=1, column=0, sticky="ew", padx=20)
        path_row.grid_columnconfigure(0, weight=1)

        self.path_field = ctk.CTkEntry(
            path_row,
            height=44,
            corner_radius=10,
            border_width=1,
            border_color=theme.LINE_STRONG,
            fg_color=theme.SHEET,
            text_color=theme.INK,
            placeholder_text_color=theme.MUTED,
            placeholder_text="Путь к папке не выбран",
            font=self._fonts["entry"],
        )
        self.path_field.grid(row=0, column=0, sticky="ew")
        # Ручной ввод пути тоже включает кнопки, а Enter сразу строит предпросмотр.
        self.path_field.bind("<KeyRelease>", self._on_path_changed)
        self.path_field.bind("<Return>", lambda _event: self.preview_files())
        self.path_field.bind(
            "<FocusIn>",
            lambda _event: self.path_field.configure(border_color=theme.COBALT),
        )
        self.path_field.bind(
            "<FocusOut>",
            lambda _event: self.path_field.configure(border_color=theme.LINE_STRONG),
        )

        self.choose_button = theme.PaperButton(
            path_row,
            style="primary",
            text="Выбрать папку",
            command=self.choose_folder,
            width=170,
            height=44,
            corner_radius=10,
            font=self._fonts["button"],
        )
        self.choose_button.grid(row=0, column=1, padx=(10, 0))

        separator = _hairline(panel)
        separator.grid(row=2, column=0, sticky="ew", padx=20, pady=(16, 14))

        self.button_frame = ctk.CTkFrame(panel, fg_color="transparent")
        self.button_frame.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 16))
        self.button_frame.grid_columnconfigure(3, weight=1)

        self.preview_button = theme.PaperButton(
            self.button_frame,
            style="secondary",
            text="Предпросмотр",
            command=self.preview_files,
            state="disabled",
            width=150,
            height=40,
            corner_radius=10,
            font=self._fonts["button"],
        )
        self.preview_button.grid(row=0, column=0)

        self.sort_button = theme.PaperButton(
            self.button_frame,
            style="ink",
            text="Сортировать файлы",
            command=self.sort_files,
            state="disabled",
            width=186,
            height=40,
            corner_radius=10,
            font=self._fonts["button"],
        )
        self.sort_button.grid(row=0, column=1, padx=(10, 0))

        self.undo_button = theme.PaperButton(
            self.button_frame,
            style="quiet",
            text="Отменить",
            command=self.undo_files,
            state="normal" if self.last_result else "disabled",
            width=116,
            height=40,
            corner_radius=10,
            font=self._fonts["button"],
        )
        self.undo_button.grid(row=0, column=2, padx=(10, 0))

        self.open_button = theme.PaperButton(
            self.button_frame,
            style="ghost",
            text="Открыть папку",
            command=self.open_folder,
            state="disabled",
            width=136,
            height=40,
            corner_radius=10,
            font=self._fonts["button"],
        )
        self.open_button.grid(row=0, column=4, sticky="e")

    def _build_preview(self):
        panel = ctk.CTkFrame(
            self,
            fg_color=theme.SHEET,
            corner_radius=16,
            border_width=1,
            border_color=theme.LINE,
        )
        panel.grid(row=3, column=0, sticky="nsew", padx=36, pady=(14, 0))
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(1, weight=1)

        heading = ctk.CTkFrame(panel, fg_color="transparent")
        heading.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 10))
        heading.grid_columnconfigure(0, weight=1)
        self._preview_title = ctk.CTkLabel(
            heading,
            text="Предпросмотр",
            font=self._fonts["section"],
            text_color=theme.INK,
            anchor="w",
        )
        self._preview_title.grid(row=0, column=0, sticky="w")
        self._preview_hint = ctk.CTkLabel(
            heading,
            text=PREVIEW_HINT,
            font=self._fonts["mono_small"],
            text_color=theme.INK_2,
            anchor="e",
        )
        self._preview_hint.grid(row=0, column=1, sticky="e")

        self.preview_box = ctk.CTkTextbox(
            panel,
            height=180,
            corner_radius=12,
            border_width=1,
            border_color=theme.LINE,
            fg_color=theme.FIELD,
            text_color=theme.INK,
            scrollbar_button_color=theme.SCROLLBAR,
            scrollbar_button_hover_color=theme.SCROLLBAR_HOVER,
            font=self._fonts["mono"],
            activate_scrollbars=True,
            padx=14,
            pady=12,
            spacing1=3,
        )
        self.preview_box.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 18))
        self._style_preview()
        self._set_preview(PREVIEW_PLACEHOLDER)

    def _build_status(self):
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=4, column=0, sticky="ew", padx=36, pady=(12, 18))
        row.grid_columnconfigure(0, weight=1)

        self.status_label = ctk.CTkLabel(
            row,
            text="",
            justify="left",
            anchor="w",
            font=self._fonts["mono"],
            text_color=theme.INK_2,
            height=20,
        )
        self.status_label.grid(row=0, column=0, sticky="nw")

        self._status_hint = ctk.CTkLabel(
            row,
            text=STATUS_HINT,
            font=self._fonts["hint"],
            text_color=theme.INK_2,
            anchor="e",
            height=20,
        )
        self._status_hint.grid(row=0, column=1, sticky="ne", padx=(16, 0))
        row.bind("<Configure>", self._on_status_resize)

    def _on_status_resize(self, event):
        """Длинная сводка переносится по строкам, а не обрезается в узком окне."""
        hint_width = self._status_hint.winfo_reqwidth()
        self.status_label.configure(wraplength=max(220, event.width - hint_width - 16))

    def _style_preview(self):
        """Теги для подсветки строк в поле предпросмотра."""
        self.preview_box.tag_config("muted", foreground=theme.INK_2)
        self.preview_box.tag_config("arrow", foreground=theme.MUTED)
        self.preview_box.tag_config("error", foreground=theme.DANGER)
        # Категории — кобальтом и полужирным; CTkTextbox не даёт менять шрифт
        # через публичный tag_config, поэтому берём шрифт у самого tk.Text.
        try:
            bold = self.preview_box._apply_font_scaling(self._fonts["mono_bold"])
            self.preview_box._textbox.tag_config("category", font=bold)
        except Exception:  # noqa: BLE001 - без жирного категории всё равно выделены цветом
            return

    def _color_preview(self, text):
        """Раскрасить строки «файл → категория», заглушки и блок ошибок."""
        in_errors = False
        for number, line in enumerate(text.split("\n"), start=1):
            start = f"{number}.0"
            end = f"{number}.end"
            if in_errors or line == "Ошибки:":
                in_errors = True
                self.preview_box.tag_add("error", start, end)
                continue
            name, arrow, _category = line.partition("  →  ")
            if not arrow:
                if line:
                    self.preview_box.tag_add("muted", start, end)
                continue
            arrow_start = len(name)
            arrow_end = arrow_start + len(arrow)
            self.preview_box.tag_add("arrow", f"{number}.{arrow_start}", f"{number}.{arrow_end}")
            self.preview_box.tag_add("category", f"{number}.{arrow_end}", end)

    def choose_folder(self):
        folder = filedialog.askdirectory(title="Выберите папку")
        if folder:
            self.path_field.delete(0, "end")
            self.path_field.insert(0, folder)
            self._on_path_changed()
            # Отмена предыдущей сортировки остаётся доступной и для другой папки.
            self.undo_button.configure(state="normal" if self.last_result else "disabled")
            self.status_label.configure(text="")
            self._set_preview("")

    def _on_path_changed(self, _event=None):
        """Включить кнопки, когда в поле появился путь (в т.ч. введённый руками)."""
        state = path_buttons_state(self.path_field.get())
        self.preview_button.configure(state=state)
        self.sort_button.configure(state=state)
        self.open_button.configure(state=state)

    def open_folder(self):
        folder = expand_path(self.path_field.get().strip())
        error = folder_error(folder)
        if error:
            messagebox.showwarning(config.APP_NAME, error)
            return
        try:
            os.startfile(folder)  # Windows-специфичный вызов: открывает Проводник
        except AttributeError:
            messagebox.showwarning(config.APP_NAME, "Открытие папки поддерживается только в Windows.")
        except OSError as exc:
            messagebox.showerror(config.APP_NAME, f"Не удалось открыть папку:\n{exc}")

    def _set_preview(self, text):
        self.preview_box.configure(state="normal")
        self.preview_box.delete("1.0", "end")
        self.preview_box.insert("1.0", text)
        self._color_preview(text)
        # Новый текст всегда показываем с начала, а не с прошлой прокрутки.
        self.preview_box.yview_moveto(0.0)
        self.preview_box.configure(state="disabled")

    def _read_folder(self):
        folder = expand_path(self.path_field.get().strip())
        error = folder_error(folder)
        if error:
            messagebox.showwarning(config.APP_NAME, error)
            return None
        return folder

    def preview_files(self):
        folder = self._read_folder()
        if folder is None:
            return

        self._set_busy(True)
        self.status_label.configure(text="Предпросмотр...")
        threading.Thread(target=self._preview_worker, args=(folder,), daemon=True).start()
        self.after(100, self._poll_progress)

    def _preview_worker(self, folder):
        try:
            plan = plan_sort(folder)
        except Exception as exc:  # noqa: BLE001 - показываем пользователю любую ошибку
            self._progress_queue.put(("error", exc))
            return
        self._progress_queue.put(("preview_done", plan))

    def _preview_done(self, plan):
        self._set_busy(False)

        lines = [
            f"{os.path.basename(src)}  →  {os.path.basename(os.path.dirname(dst))}"
            for src, dst in plan.moves
        ]
        preview = _capped_preview(lines) if lines else "Нет файлов для перемещения."

        if plan.errors:
            preview += "\n\nОшибки:\n" + "\n".join(plan.errors)

        self._set_preview(preview)
        self.status_label.configure(text=plan.summary())
        self.undo_button.configure(state="normal" if self.last_result else "disabled")

    def _set_busy(self, busy):
        """На время сортировки блокируем кнопки, чтобы не запустить её дважды."""
        has_folder = bool(self.path_field.get().strip())
        active = "normal" if has_folder and not busy else "disabled"
        self.choose_button.configure(state="disabled" if busy else "normal")
        self.preview_button.configure(state=active)
        self.sort_button.configure(state=active)
        self.open_button.configure(state=active)
        self.undo_button.configure(
            state="normal" if self.last_result and not busy else "disabled"
        )

    def sort_files(self):
        folder = self._read_folder()
        if folder is None:
            return

        self._set_busy(True)
        self.status_label.configure(text="Сортировка...")
        threading.Thread(target=self._sort_worker, args=(folder,), daemon=True).start()
        self.after(100, self._poll_progress)

    def _sort_worker(self, folder):
        try:
            plan = plan_sort(folder)
            result = apply_plan(plan, on_progress=self._queue_progress)
        except Exception as exc:  # noqa: BLE001 - показываем пользователю любую ошибку
            self._progress_queue.put(("error", exc))
            return
        self._progress_queue.put(("done", result))

    def _queue_progress(self, done, total, source):
        self._progress_queue.put(("progress", (done, total, source)))

    def _poll_progress(self):
        finished = False
        try:
            while True:
                kind, payload = self._progress_queue.get_nowait()
                if kind == "progress":
                    done, total, source = payload
                    self.status_label.configure(
                        text=f"Сортировка: {done} из {total} — {os.path.basename(source)}"
                    )
                elif kind == "done":
                    finished = True
                    self._sort_done(payload)
                elif kind == "preview_done":
                    finished = True
                    self._preview_done(payload)
                else:
                    finished = True
                    self._sort_failed(payload)
        except queue.Empty:
            pass

        if not finished:
            self.after(100, self._poll_progress)

    def _sort_done(self, result):
        self.last_result = result if result.moved_paths else None
        if self.last_result:
            save_history(result.moved_paths)
        self._set_busy(False)

        self._set_preview(self._result_preview(result))
        self.status_label.configure(text=result.summary())
        if result.errors:
            messagebox.showwarning(config.APP_NAME, result.summary())
        else:
            messagebox.showinfo(config.APP_NAME, result.summary())

    def _sort_failed(self, exc):
        self._set_busy(False)
        self.status_label.configure(text="")
        messagebox.showerror(config.APP_NAME, f"Непредвиденная ошибка:\n{exc}")

    def _result_preview(self, result):
        lines = [
            f"{os.path.basename(src)}  →  {os.path.basename(os.path.dirname(dst))}"
            for src, dst in result.moved_paths
        ]
        return _capped_preview(lines) if lines else "Нет файлов для перемещения."

    def undo_files(self):
        if not self.last_result:
            return

        try:
            undo = undo_sort(self.last_result)
        except Exception as exc:
            messagebox.showerror(config.APP_NAME, f"Непредвиденная ошибка:\n{exc}")
            return

        # Если часть файлов вернуть не удалось, отмена остаётся доступной для повтора.
        if self.last_result.moved_paths:
            save_history(self.last_result.moved_paths)
            self.undo_button.configure(state="normal")
        else:
            self.last_result = None
            clear_history()
            self.undo_button.configure(state="disabled")

        self._set_preview(self._result_preview(undo) if undo.moved_paths else "")
        self.status_label.configure(text=undo.summary())
        if undo.errors:
            messagebox.showwarning(config.APP_NAME, undo.summary())
        else:
            messagebox.showinfo(config.APP_NAME, undo.summary())
