import os
import queue
import threading

import customtkinter as ctk
from tkinter import filedialog, messagebox

import config
from core.history import clear_history, load_history, save_history
from core.organizer import SortResult, plan_sort, apply_plan, undo_sort
from core.paths import expand_path


# Сколько строк предпросмотра показывать в окне, чтобы не подвесить интерфейс.
PREVIEW_LIMIT = 500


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


class App(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode(config.APPEARANCE_MODE)
        ctk.set_default_color_theme(config.COLOR_THEME)
        super().__init__()
        self.title(f"{config.APP_NAME} {config.VERSION}")
        self.geometry(config.WINDOW_SIZE)
        self.minsize(820, 560)

        # Отмена доступна и после перезапуска: история последней сортировки хранится на диске.
        saved_pairs = load_history()
        self.last_result = SortResult.from_paths(saved_pairs) if saved_pairs else None
        # Долгая сортировка идёт в отдельном потоке, прогресс передаётся через очередь.
        self._progress_queue = queue.Queue()
        self._build()

    def _build(self):
        self.label = ctk.CTkLabel(
            self,
            text=config.APP_NAME,
            font=ctk.CTkFont(size=28, weight="bold"),
        )
        self.label.pack(pady=(30, 15))

        self.choose_button = ctk.CTkButton(
            self,
            text="Выбрать папку",
            command=self.choose_folder,
        )
        self.choose_button.pack(pady=10)

        self.path_field = ctk.CTkEntry(
            self,
            width=600,
            placeholder_text="Путь к папке не выбран",
        )
        self.path_field.pack(pady=10)
        # Ручной ввод пути тоже включает кнопки, а Enter сразу строит предпросмотр.
        self.path_field.bind("<KeyRelease>", self._on_path_changed)
        self.path_field.bind("<Return>", lambda _event: self.preview_files())

        self.button_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.button_frame.pack(pady=10)

        self.preview_button = ctk.CTkButton(
            self.button_frame,
            text="Предпросмотр",
            command=self.preview_files,
            state="disabled",
        )
        self.preview_button.pack(side="left", padx=5)

        self.sort_button = ctk.CTkButton(
            self.button_frame,
            text="Сортировать файлы",
            command=self.sort_files,
            state="disabled",
        )
        self.sort_button.pack(side="left", padx=5)

        self.undo_button = ctk.CTkButton(
            self.button_frame,
            text="Отменить",
            command=self.undo_files,
            state="normal" if self.last_result else "disabled",
            fg_color="#8a4b1f",
            hover_color="#6d3b18",
        )
        self.undo_button.pack(side="left", padx=5)

        self.open_button = ctk.CTkButton(
            self.button_frame,
            text="Открыть папку",
            command=self.open_folder,
            state="disabled",
            fg_color="transparent",
            border_width=1,
        )
        self.open_button.pack(side="left", padx=5)

        self.preview_box = ctk.CTkTextbox(self, width=760, height=220, activate_scrollbars=True)
        self.preview_box.pack(pady=10)
        self.preview_box.insert("1.0", "Предпросмотр появится здесь.")
        self.preview_box.configure(state="disabled")

        self.status_label = ctk.CTkLabel(self, text="", justify="left")
        self.status_label.pack(pady=10)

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
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning(config.APP_NAME, "Папка не найдена.")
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
