"""Каталог недельных отчётов, данные по неделе и сравнение периодов."""

import json
import re
from datetime import date, timedelta

from flask import Blueprint, jsonify, request

from settings import DATA_DIR

from .factories import normalize_sbszh_factory_report, sbszh_factory_catalog
from .weekly import compare_weeks

api = Blueprint("inquiries", __name__, url_prefix="/api")
DIVISIONS = {"broker": "BRO", "ukp": "УКП", "sfn": "СФН", "sbszh": "СБСЖ"}
WEEK = r"\d{2}\.\d{2}-\d{2}\.\d{2}"
FILENAME_WEEK = re.compile(r"(\d{2}\.\d{2})\s*(?:по|-)\s*(\d{2}\.\d{2})", re.I)


def _normalize_broker_period(payload, week_token, week_key=None):
    """В старых файлах без даты период восстанавливается по неделе выгрузки 2026 года."""
    period = payload.get("период_выгрузки") or {}
    try:
        start = date.fromisoformat(period["дата_начала"])
        end = date.fromisoformat(period["дата_окончания"])
        if 2020 <= start.year <= end.year <= 2035 and start <= end:
            return payload
    except (ValueError, KeyError, TypeError):
        pass
    if week_key:
        start = date.fromisoformat(week_key)
        end = start + timedelta(days=6)
    else:
        day, month, last_day, last_month = map(int, re.split("[.-]", week_token))
        start = date(2026, month, day)
        end = date(start.year + (last_month < month), last_month, last_day)
    payload["период_выгрузки"] = {
        **(period if isinstance(period, dict) else {}),
        "дата_начала": start.isoformat(),
        "дата_окончания": end.isoformat(),
    }
    return payload


def _broker_week_report_candidates(tribe, week=None):
    """Сначала каталог дивизиона, затем старые каталоги BRO. Внутри — свежие файлы первыми."""
    directories = [DATA_DIR / "База Обращения" / DIVISIONS[tribe]]
    if tribe == "broker":
        directories += [DATA_DIR / "Обращения", DATA_DIR]
    candidates = []
    for directory in directories:
        files = []
        for path in directory.glob("*.json"):
            match = FILENAME_WEEK.search(path.name)
            if not match or not path.is_file():
                continue
            token = "-".join(match.groups())
            if week is None or token == week:
                files.append((path.stat().st_mtime, token, path.name, path))
        candidates.extend(sorted(files, reverse=True))
    return candidates


@api.get("/broker-week-reports")
def broker_week_reports():
    """Возвращает список недель, для которых есть JSON-отчёты ЕРО."""
    tribe = (request.args.get("tribe") or "broker").strip()
    if tribe not in DIVISIONS:
        return jsonify({"success": False, "error": "Неизвестный дивизион обращений"}), 400
    candidates = _broker_week_report_candidates(tribe=tribe)
    weeks = []
    themes = []
    factories = {}
    seen = set()
    for _mtime, week_token, filename, file_path in candidates:
        if week_token in seen:
            continue
        seen.add(week_token)
        entry = {"week": week_token, "filename": filename}
        try:
            with open(file_path, "r", encoding="utf-8") as report_file:
                payload = _normalize_broker_period(json.load(report_file), week_token)
            period = payload["период_выгрузки"]
            entry["week_key"] = period["дата_начала"]
            entry["end_date"] = period["дата_окончания"]
            if tribe == "sbszh":
                factory_catalog = sbszh_factory_catalog(payload)
                entry["factories"] = [factory["id"] for factory in factory_catalog]
                for factory in factory_catalog:
                    current = factories.setdefault(
                        factory["id"],
                        {
                            "id": factory["id"],
                            "label": factory["label"],
                            "operations": [],
                            "operations_by_week": {},
                        },
                    )
                    current["operations_by_week"][entry["week_key"]] = factory["counts"]
                    for operation in factory["operations"]:
                        if operation not in current["operations"]:
                            current["operations"].append(operation)
            else:
                report_root = payload.get("отчет_для_команд") or {}
                for theme in report_root:
                    if theme not in themes:
                        themes.append(theme)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            division_label = DIVISIONS[tribe]
            return jsonify(
                {"success": False, "error": f"Ошибка чтения отчёта {division_label}: {exc}"}
            ), 500
        weeks.append(entry)

    weeks.sort(key=lambda item: item["week_key"])
    return jsonify(
        {"success": True, "weeks": weeks, "themes": themes, "factories": list(factories.values())}
    )


@api.get("/broker-week-report")
def broker_week_report():
    """Возвращает JSON-отчёт брокера по токену недели в имени файла (например 10.08-16.08)."""
    tribe = (request.args.get("tribe") or "broker").strip()
    if tribe not in DIVISIONS:
        return jsonify({"success": False, "error": "Неизвестный дивизион обращений"}), 400
    factory = (request.args.get("factory") or "").strip()
    if tribe == "sbszh" and factory not in ("НСЖ", "ИСЖ"):
        return jsonify({"success": False, "error": "Выберите фабрику: НСЖ или ИСЖ"}), 400
    week = (request.args.get("week") or "").strip()
    if not week:
        return jsonify({"success": False, "error": "Не указана неделя"}), 400

    if not re.fullmatch(WEEK, week):
        return jsonify({"success": False, "error": "Неверный формат недели (ожидается ДД.ММ-ДД.ММ)"}), 400

    candidates = _broker_week_report_candidates(week=week, tribe=tribe)
    if not candidates:
        return jsonify({"success": False, "error": f"JSON за неделю {week} не найден"}), 404

    _, _, filename, file_path = candidates[0]
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        return jsonify({"success": False, "error": f"Ошибка чтения JSON: {exc}"}), 500

    week_key = (request.args.get("week_key") or "").strip()
    payload = _normalize_broker_period(payload, week, week_key or None)
    if tribe == "sbszh":
        try:
            payload = normalize_sbszh_factory_report(payload, factory)
        except ValueError as exc:
            return jsonify({"success": False, "error": str(exc)}), 404

    return jsonify({"success": True, "filename": filename, "week": week, "data": payload})


@api.get("/inquiries-weekly-comparison")
def inquiries_weekly_comparison():
    """Сравнивает число обращений по теме за выбранные недели."""
    tribe = (request.args.get("tribe") or "broker").strip()
    factory = (request.args.get("factory") or "").strip()
    week = (request.args.get("week") or "").strip()
    theme = (request.args.get("theme") or "").strip()
    selected_weeks = request.args.getlist("period")
    if (
        tribe not in DIVISIONS
        or not theme
        or len(theme) > 250
        or week not in selected_weeks
        or len(selected_weeks) > 53
        or any(not re.fullmatch(WEEK, period) for period in selected_weeks)
    ):
        return jsonify({"success": False, "error": "Некорректные параметры отчёта"}), 400
    if tribe == "sbszh" and factory not in ("НСЖ", "ИСЖ"):
        return jsonify({"success": False, "error": "Выберите фабрику"}), 400
    try:
        comparison = compare_weeks(
            _broker_week_report_candidates(tribe=tribe),
            theme,
            week,
            selected_weeks,
            tribe,
            factory,
            _normalize_broker_period,
        )
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 404
    return jsonify(success=True, **comparison)
