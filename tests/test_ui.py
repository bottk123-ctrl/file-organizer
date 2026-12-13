import pytest

try:
    from ui.app import folder_error, path_buttons_state
except ImportError as exc:  # pragma: no cover - окружение без GUI (нет customtkinter)
    pytest.skip(f"UI недоступен: {exc}", allow_module_level=True)


def test_buttons_enabled_for_typed_path():
    assert path_buttons_state("C:\\Downloads") == "normal"


def test_buttons_disabled_for_empty_field():
    assert path_buttons_state("") == "disabled"


def test_buttons_disabled_for_spaces_only():
    assert path_buttons_state("   ") == "disabled"


def test_folder_error_for_empty_field():
    assert folder_error("") == "Сначала выберите папку."


def test_folder_error_for_file(tmp_path):
    target = tmp_path / "photo.jpg"
    target.write_text("x", encoding="utf-8")

    assert folder_error(str(target)) == "Это файл, а не папка."


def test_folder_error_for_missing_folder(tmp_path):
    assert folder_error(str(tmp_path / "nope")) == "Папка не найдена."


def test_folder_error_accepts_real_folder(tmp_path):
    assert folder_error(str(tmp_path)) is None
