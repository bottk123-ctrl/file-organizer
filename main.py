import argparse
import json
import os

import config
from core.history import clear_history, load_history, save_history
from core.organizer import SortResult, apply_plan, plan_sort, plan_undo, undo_sort
from core.paths import expand_path
from core.rules import OTHER_CATEGORY, build_lookup


def build_parser():
    parser = argparse.ArgumentParser(
        prog="file-organizer",
        description="Сортировка файлов по категориям. Без аргументов открывается окно приложения.",
    )
    parser.add_argument("-f", "--folder", help="папка для сортировки")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="показать план перемещений (или отмены), ничего не меняя",
    )
    parser.add_argument(
        "--undo",
        action="store_true",
        help="отменить последнюю сортировку (с --dry-run — только показать)",
    )
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="не спрашивать подтверждение перед перемещением",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="вывести результат в JSON (удобно для скриптов)",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{config.APP_NAME} {config.VERSION}",
    )
    parser.add_argument(
        "--list-categories",
        action="store_true",
        help="показать категории и их расширения (с учётом пользовательских правил)",
    )
    return parser


def _moves_payload(moves):
    return [
        {
            "source": source,
            "destination": destination,
            "category": os.path.basename(os.path.dirname(destination)),
        }
        for source, destination in moves
    ]


def _plan_payload(plan, folder, mode):
    return {
        "mode": mode,
        "folder": folder,
        "planned": len(plan.moves),
        "ignored": plan.ignored,
        "moves": _moves_payload(plan.moves),
        "errors": plan.errors,
    }


def _print_json(payload):
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _print_plan(plan):
    if not plan.moves:
        print("Нет файлов для перемещения.")
    for source, destination in plan.moves:
        category = os.path.basename(os.path.dirname(destination))
        print(f"{os.path.basename(source)}  ->  {category}")
    print()
    print(plan.summary())


def _categories_payload():
    grouped = {}
    for extension, category in build_lookup().items():
        grouped.setdefault(category, set()).add(extension)
    return {
        "other": OTHER_CATEGORY,
        "categories": {
            category: sorted(extensions)
            for category, extensions in sorted(grouped.items())
        },
    }


def _print_categories():
    payload = _categories_payload()
    for category, extensions in payload["categories"].items():
        print(f"{category} ({len(extensions)}): {', '.join(extensions)}")
    print(f"{payload['other']}: все остальные расширения")


def _run_undo(args):
    pairs = load_history()
    if not pairs:
        message = "Нет сохранённой сортировки для отмены."
        if args.json:
            _print_json({"mode": "undo", "restored": 0, "remaining": 0, "errors": [message]})
        else:
            print(message)
        return 1

    result = SortResult.from_paths(pairs)

    if args.dry_run:
        restorable, errors = plan_undo(result)
        if args.json:
            _print_json(
                {
                    "mode": "undo-dry-run",
                    "restorable": len(restorable),
                    "moves": _moves_payload(restorable),
                    "errors": errors,
                }
            )
        else:
            if not restorable:
                print("Нет файлов для восстановления.")
            for source, destination in restorable:
                print(f"{os.path.basename(destination)}  ->  {os.path.dirname(source)}")
            if errors:
                print()
                print("\n".join(errors))
        # Как и реальная отмена: если вернуть нечего, это не успех.
        return 0 if restorable else 1

    undo = undo_sort(result)
    if result.moved_paths:
        save_history(result.moved_paths)
    else:
        clear_history()

    if args.json:
        _print_json(
            {
                "mode": "undo",
                "restored": undo.moved,
                "remaining": len(result.moved_paths),
                "errors": undo.errors,
            }
        )
    else:
        print(undo.summary())
    return 0 if undo.moved else 1


def _fail_cli(args, message, mode="sort", folder=None):
    """Ошибка в том же формате, что и успешный вывод: текст или JSON."""
    if args.json:
        payload = {"mode": mode, "errors": [message]}
        if folder is not None:
            payload["folder"] = folder
        _print_json(payload)
    else:
        print(message)
    return 1


def run_cli(args):
    if args.list_categories:
        if args.folder or args.undo:
            return _fail_cli(
                args,
                "Флаг --list-categories нельзя совмещать с --folder или --undo.",
                mode="categories",
            )
        if args.json:
            _print_json(_categories_payload())
        else:
            _print_categories()
        return 0

    if args.undo:
        if args.folder:
            return _fail_cli(
                args,
                "Флаг --undo нельзя совмещать с --folder.",
                mode="undo",
            )
        return _run_undo(args)

    if not args.folder:
        return _fail_cli(args, "Укажите папку через --folder.")

    folder = expand_path(args.folder)
    if not os.path.isdir(folder):
        if os.path.isfile(folder):
            return _fail_cli(args, f"Это файл, а не папка: {folder}", folder=folder)
        return _fail_cli(args, f"Папка не найдена: {folder}", folder=folder)

    plan = plan_sort(folder)
    if plan.errors:
        if args.json:
            _print_json(_plan_payload(plan, folder, "dry-run" if args.dry_run else "sort"))
        else:
            print(plan.summary())
        return 1

    if args.dry_run:
        if args.json:
            _print_json(_plan_payload(plan, folder, "dry-run"))
        else:
            _print_plan(plan)
        return 0

    if not plan.moves:
        # Сортировать нечего: не спрашиваем подтверждение и ничего не трогаем.
        if args.json:
            _print_json(
                {
                    "mode": "sort",
                    "folder": folder,
                    "moved": 0,
                    "ignored": plan.ignored,
                    "moves": [],
                    "errors": [],
                }
            )
        else:
            print("Нет файлов для перемещения.")
        return 0

    if args.json and not args.yes:
        return _fail_cli(args, "Для --json при реальной сортировке добавьте --yes.", folder=folder)

    if not args.yes:
        try:
            answer = input(f"Переместить файлов: {len(plan.moves)}? [y/N] ")
        except EOFError:
            # Запуск из скрипта без stdin: считаем это отказом, а не падением.
            print("Отменено.")
            return 0
        if answer.strip().lower() not in {"y", "yes", "д", "да"}:
            print("Отменено.")
            return 0

    result = apply_plan(plan)
    if result.moved_paths:
        save_history(result.moved_paths)

    if args.json:
        _print_json(
            {
                "mode": "sort",
                "folder": folder,
                "moved": result.moved,
                "ignored": result.ignored,
                "moves": _moves_payload(result.moved_paths),
                "errors": result.errors,
            }
        )
    else:
        print(result.summary())
    return 0 if not result.errors else 1


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    # Любой флаг командной строки означает CLI-режим: без папки будет ошибка,
    # а не неожиданное открытие окна (кроме --list-categories и --undo).
    if (
        args.folder
        or args.undo
        or args.list_categories
        or args.dry_run
        or args.json
        or args.yes
    ):
        return run_cli(args)

    # Окно импортируется лениво, чтобы CLI работал и без графической сессии.
    from ui.app import App

    App().mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
