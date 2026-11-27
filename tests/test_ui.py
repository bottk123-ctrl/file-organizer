import pytest

try:
    from ui.app import path_buttons_state
except Exception as exc:  # pragma: no cover - окружение без GUI (например, headless CI)
    pytest.skip(f"UI недоступен: {exc}", allow_module_level=True)


def test_buttons_enabled_for_typed_path():
    assert path_buttons_state("C:\\Downloads") == "normal"


def test_buttons_disabled_for_empty_field():
    assert path_buttons_state("") == "disabled"


def test_buttons_disabled_for_spaces_only():
    assert path_buttons_state("   ") == "disabled"
