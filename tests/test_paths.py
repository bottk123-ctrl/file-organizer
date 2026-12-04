import os

from core.paths import expand_path


def test_expand_path_handles_home():
    assert expand_path("~") == os.path.expanduser("~")


def test_expand_path_handles_env_var(monkeypatch):
    monkeypatch.setenv("FILE_ORGANIZER_TEST_DIR", r"C:\tmp\files")

    assert expand_path(r"%FILE_ORGANIZER_TEST_DIR%\photos") == r"C:\tmp\files\photos"


def test_expand_path_keeps_plain_path():
    assert expand_path(r"C:\Downloads") == r"C:\Downloads"
