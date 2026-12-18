"""Сборка HTML из JSON CSI в отдельном процессе."""

import json
import logging
import re
import sys
from pathlib import Path
from uuid import uuid4

from csi.reports import build_html_buffer_from_json_reports, resolve_json_paths_for_period_type
from settings import CSI_FOLDERS, OUTPUT_DIR, csi_directory

PARAMETERS = {"--event_type", "--period_type", "--tribe_type", "--json_dir"}


def parse_request(data):
    """Принимает параметры отчёта в формате платформы. Пути к скриптам не исполняются."""
    if not isinstance(data, dict) or data.get("scriptPath") != "csi_json_report.py":
        raise ValueError("Поддерживается только сборка CSI из JSON")
    args = data.get("args")
    if not isinstance(args, list) or len(args) % 2:
        raise ValueError("Ожидаются пары параметров в args")
    params = {}
    for flag, value in zip(args[::2], args[1::2]):
        if not isinstance(flag, str) or flag not in PARAMETERS:
            raise ValueError("Неизвестный параметр анализа")
        if flag in params or type(value) not in (str, int) or "\0" in str(value):
            raise ValueError(f"Некорректный параметр {flag}")
        params[flag] = str(value).strip()

    trigger = params.get("--event_type", "")
    period = params.get("--period_type", "")
    if not re.fullmatch(r"[1-9][0-9]{0,9}", trigger):
        raise ValueError("Неверный номер триггера (event_type)")
    if not period:
        raise ValueError("Не указан период (period_type)")

    tribe = params.get("--tribe_type") or "broker"
    directory = csi_directory(tribe).resolve()
    if params.get("--json_dir"):
        selected = Path(params["--json_dir"]).resolve()
        if selected not in {csi_directory(t).resolve() for t in CSI_FOLDERS}:
            raise ValueError("Каталог JSON не подключён к сервису")
        if "--tribe_type" in params and selected != directory:
            raise ValueError("Каталог JSON не соответствует дивизиону")
        directory = selected
    return int(trigger), period, str(directory)


def emit(**event):
    print(json.dumps(event, ensure_ascii=False), flush=True)


def main():
    try:
        trigger, period, directory = parse_request(json.load(sys.stdin))
        emit(progress=10, status="Поиск помесячных отчётов")
        paths = resolve_json_paths_for_period_type(directory, trigger, period)
        emit(progress=35, status="Сборка HTML")
        report = build_html_buffer_from_json_reports(paths, trigger)
        OUTPUT_DIR.mkdir(exist_ok=True)
        path = OUTPUT_DIR / f"CSI_report_{trigger}_{uuid4().hex}.html"
        path.write_bytes(report.getvalue())
        emit(completed=True, progress=100, status="Анализ завершен!", file_path=path.name)
        return 0
    except (FileNotFoundError, ValueError) as exc:
        emit(error=str(exc))
    except Exception:
        logging.exception("Ошибка сборки отчёта CSI")
        emit(error="Не удалось сформировать отчёт CSI")
    return 1


if __name__ == "__main__":
    sys.exit(main())
