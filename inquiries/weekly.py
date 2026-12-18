"""Показатели обращений по выбранным неделям из JSON."""

import json
from datetime import date
from pathlib import Path

from .factories import normalize_sbszh_factory_report


def compact_week(payload, theme, token):
    root = payload.get("отчет_для_команд") or {}
    category = next((v for k, v in root.items() if k.strip().casefold() == theme.strip().casefold()), None)
    if not isinstance(category, dict):
        return None
    period = payload.get("период_выгрузки") or {}
    start = date.fromisoformat(period["дата_начала"]).isoformat()
    subs = []
    for sub in category.get("subcategories") or []:
        subs.append(
            {
                "id": str(sub.get("subcategory_id") or sub.get("name") or ""),
                "name": str(sub.get("name") or ""),
                "count": int(sub.get("count") or 0),
            }
        )
    return {
        "start": start,
        "label": token,
        "total": int(category.get("total") or 0),
        "share": category.get("percent"),
        "subcategories": subs,
    }


def compare_weeks(candidates, theme, week, selected_weeks, tribe, factory, normalize):
    """Собирает показатели по выбранным неделям."""
    selected_weeks = set(selected_weeks)
    records = {}
    seen = set()
    for _, token, _, path in candidates:
        if token not in selected_weeks or token in seen:
            continue
        seen.add(token)
        try:
            payload = normalize(json.loads(Path(path).read_text(encoding="utf-8")), token)
            if tribe == "sbszh":
                payload = normalize_sbszh_factory_report(payload, factory)
            record = compact_week(payload, theme, token)
            if record:
                records[token] = record
        except (OSError, ValueError, TypeError, KeyError):
            continue
    if week not in records:
        raise ValueError("Нет данных категории за активную неделю")
    periods = sorted(records.values(), key=lambda record: record["start"])
    comparison = [record for record in periods if record["label"] != week]
    average = sum(record["total"] for record in comparison) / len(comparison) if comparison else None
    computed = {
        "other_selected_periods_average": average,
        "active_vs_average_percent": (records[week]["total"] / average - 1) * 100 if average else None,
    }
    return {
        "division": tribe,
        "factory": factory,
        "category": theme,
        "active_week": week,
        "selected_weeks": sorted(selected_weeks),
        "periods": periods,
        "unavailable_weeks": sorted(selected_weeks - records.keys()),
        "computed": computed,
    }
