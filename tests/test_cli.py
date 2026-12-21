import json
import os

from main import build_parser, main


def _touch(folder, name):
    path = os.path.join(str(folder), name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("x")
    return path


def test_help_mentions_undo_dry_run():
    assert "--dry-run" in build_parser().format_help()


def test_dry_run_does_not_move_files(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    _touch(tmp_path, "photo.jpg")

    code = main(["--folder", str(tmp_path), "--dry-run"])

    assert code == 0
    assert os.path.isfile(tmp_path / "photo.jpg")
    assert "Изображения" in capsys.readouterr().out


def test_sort_with_yes_moves_files(tmp_path, monkeypatch):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    _touch(tmp_path, "photo.jpg")

    code = main(["--folder", str(tmp_path), "--yes"])

    assert code == 0
    assert os.path.isfile(tmp_path / "Изображения" / "photo.jpg")


def test_sort_asks_for_confirmation(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    _touch(tmp_path, "photo.jpg")
    monkeypatch.setattr("builtins.input", lambda _prompt: "n")

    code = main(["--folder", str(tmp_path)])

    assert code == 0
    assert os.path.isfile(tmp_path / "photo.jpg")
    assert "Отменено" in capsys.readouterr().out


def test_confirmation_without_stdin_cancels(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    _touch(tmp_path, "photo.jpg")

    def _no_stdin(_prompt):
        raise EOFError

    monkeypatch.setattr("builtins.input", _no_stdin)

    code = main(["--folder", str(tmp_path)])

    assert code == 0
    assert os.path.isfile(tmp_path / "photo.jpg")
    assert "Отменено" in capsys.readouterr().out


def test_undo_dry_run_keeps_files_in_place(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    _touch(tmp_path, "photo.jpg")
    main(["--folder", str(tmp_path), "--yes"])

    code = main(["--undo", "--dry-run"])

    out = capsys.readouterr().out
    assert code == 0
    assert "photo.jpg" in out
    assert os.path.isfile(tmp_path / "Изображения" / "photo.jpg")
    assert not os.path.isfile(tmp_path / "photo.jpg")


def test_undo_dry_run_json_output(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    _touch(tmp_path, "photo.jpg")
    main(["--folder", str(tmp_path), "--yes"])
    capsys.readouterr()  # отбрасываем вывод сортировки, оставляем только вывод отмены

    code = main(["--undo", "--dry-run", "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["mode"] == "undo-dry-run"
    assert payload["restorable"] == 1
    assert payload["moves"][0]["category"] == "Изображения"


def test_undo_dry_run_without_history_returns_error(tmp_path, monkeypatch):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))

    assert main(["--undo", "--dry-run"]) == 1


def test_undo_dry_run_reports_nothing_restorable(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    _touch(tmp_path, "photo.jpg")
    main(["--folder", str(tmp_path), "--yes"])
    # Исходное место снова занято — вернуть файл некуда.
    _touch(tmp_path, "photo.jpg")
    capsys.readouterr()

    code = main(["--undo", "--dry-run"])

    out = capsys.readouterr().out
    assert code == 1
    assert "Нет файлов для восстановления" in out
    assert "на исходном месте уже есть файл" in out


def test_folder_accepts_env_var(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("FILE_ORGANIZER_TEST_DIR", str(tmp_path))
    _touch(tmp_path, "photo.jpg")

    code = main(["--folder", "%FILE_ORGANIZER_TEST_DIR%", "--dry-run"])

    out = capsys.readouterr().out
    assert code == 0
    assert "Изображения" in out


def test_missing_folder_json_reports_json_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))

    code = main(["--folder", str(tmp_path / "nope"), "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["mode"] == "sort"
    assert "Папка не найдена" in payload["errors"][0]


def test_file_instead_of_folder_reports_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    target = _touch(tmp_path, "photo.jpg")

    code = main(["--folder", str(target)])

    out = capsys.readouterr().out
    assert code == 1
    assert "не папка" in out


def test_json_without_yes_reports_json_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    _touch(tmp_path, "photo.jpg")

    code = main(["--folder", str(tmp_path), "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["errors"] == ["Для --json при реальной сортировке добавьте --yes."]


def test_empty_folder_sort_exits_without_confirmation(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))

    def _no_input(_prompt):
        raise AssertionError("подтверждение не должно запрашиваться")

    monkeypatch.setattr("builtins.input", _no_input)

    code = main(["--folder", str(tmp_path)])

    assert code == 0
    assert "Нет файлов для перемещения" in capsys.readouterr().out
    assert not os.path.exists(tmp_path / "data" / "last-sort.json")


def test_empty_folder_json_reports_zero_moves(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))

    code = main(["--folder", str(tmp_path), "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["mode"] == "sort"
    assert payload["moved"] == 0
    assert payload["moves"] == []


def test_cli_flags_without_folder_report_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))

    code = main(["--dry-run"])

    out = capsys.readouterr().out
    assert code == 1
    assert "Укажите папку" in out


def test_json_flag_without_folder_reports_json_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))

    code = main(["--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["errors"] == ["Укажите папку через --folder."]


def test_undo_cannot_be_combined_with_folder(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))

    code = main(["--folder", str(tmp_path), "--undo"])

    out = capsys.readouterr().out
    assert code == 1
    assert "нельзя совмещать" in out


def test_undo_restores_last_sort(tmp_path, monkeypatch):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    _touch(tmp_path, "photo.jpg")
    main(["--folder", str(tmp_path), "--yes"])

    code = main(["--undo"])

    assert code == 0
    assert os.path.isfile(tmp_path / "photo.jpg")
    assert not os.path.exists(tmp_path / "Изображения")


def test_undo_without_history_returns_error(tmp_path, monkeypatch):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))

    assert main(["--undo"]) == 1


def test_missing_folder_returns_error(tmp_path, monkeypatch):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))

    assert main(["--folder", str(tmp_path / "nope")]) == 1


def test_version_flag(capsys):
    try:
        main(["--version"])
    except SystemExit as exc:  # argparse выходит через SystemExit
        assert exc.code == 0
    assert "File Organizer" in capsys.readouterr().out


def test_list_categories_output(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))

    code = main(["--list-categories"])

    out = capsys.readouterr().out
    assert code == 0
    assert "Изображения" in out
    assert ".jpg" in out
    assert "все остальные расширения" in out


def test_list_categories_json_output(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))

    code = main(["--list-categories", "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert ".jpg" in payload["categories"]["Изображения"]
    assert payload["other"] == "Прочее"


def test_list_categories_includes_custom_rules(tmp_path, monkeypatch, capsys):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "categories.json").write_text(
        '{"Музыка": [".flp"]}', encoding="utf-8"
    )
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(data_dir))

    code = main(["--list-categories", "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["categories"]["Музыка"] == [".flp"]


def test_list_categories_cannot_be_combined_with_folder(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))

    code = main(["--folder", str(tmp_path), "--list-categories"])

    out = capsys.readouterr().out
    assert code == 1
    assert "нельзя совмещать" in out


def test_dry_run_json_output(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    _touch(tmp_path, "photo.jpg")

    code = main(["--folder", str(tmp_path), "--dry-run", "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["mode"] == "dry-run"
    assert payload["planned"] == 1
    assert payload["moves"][0]["category"] == "Изображения"
    assert os.path.isfile(tmp_path / "photo.jpg")


def test_sort_json_output(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    _touch(tmp_path, "photo.jpg")
    _touch(tmp_path, "song.mp3")

    code = main(["--folder", str(tmp_path), "--yes", "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["mode"] == "sort"
    assert payload["moved"] == 2
    assert {move["category"] for move in payload["moves"]} == {"Изображения", "Аудио"}


def test_json_sort_without_yes_is_refused(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    _touch(tmp_path, "photo.jpg")

    code = main(["--folder", str(tmp_path), "--json"])

    assert code == 1
    assert os.path.isfile(tmp_path / "photo.jpg")
    assert "--yes" in capsys.readouterr().out


def test_undo_json_output(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FILE_ORGANIZER_DATA_DIR", str(tmp_path / "data"))
    _touch(tmp_path, "photo.jpg")
    main(["--folder", str(tmp_path), "--yes"])
    capsys.readouterr()  # отбрасываем вывод сортировки

    code = main(["--undo", "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["mode"] == "undo"
    assert payload["restored"] == 1
    assert payload["remaining"] == 0
