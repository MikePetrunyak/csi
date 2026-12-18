"""Подготовка операций и статистики СБСЖ по фабрикам."""

from copy import deepcopy


def _is_sbszh_operation_visible(factory, operation):
    return bool(operation) and not (
        factory == "ИСЖ" and operation.casefold() in {"100% возврат взносов", "восстановление"}
    )


def sbszh_factory_catalog(payload):
    report = payload.get("отчет_для_команд") or {}
    result = []
    for factory in ("НСЖ", "ИСЖ"):
        if factory not in report:
            continue
        operations = {}
        for group in report[factory].values():
            for subcategory in group.get("subcategories", []):
                operation = (subcategory.get("operation") or "").strip()
                if _is_sbszh_operation_visible(factory, operation):
                    operations.setdefault(operation, []).append(subcategory)
        stats = payload.get("фабрики_операции", {}).get(factory, [])
        counts = {row["операция"]: row["количество"] for row in stats}
        for operation, subs in operations.items():
            counts.setdefault(operation, sum(sub.get("count", 0) for sub in subs))
        ordered = [
            operation for operation, count in counts.items() if count > 0 and operation in operations
        ]
        result.append(
            {
                "id": factory,
                "label": factory,
                "operations": ordered,
                "counts": {operation: counts[operation] for operation in ordered},
            }
        )
    return result


def normalize_sbszh_factory_report(payload, factory):
    """Keep factory operation totals and regroup source subcategories by operation."""
    if factory not in ("НСЖ", "ИСЖ"):
        raise ValueError("Выберите фабрику: НСЖ или ИСЖ")
    report = payload.get("отчет_для_команд") or {}
    if factory not in report:
        raise ValueError(f"В отчёте нет данных фабрики {factory}")

    operations = {}
    for group in report[factory].values():
        for source in group.get("subcategories", []):
            operation = (source.get("operation") or "").strip()
            if _is_sbszh_operation_visible(factory, operation):
                operations.setdefault(operation, []).append(deepcopy(source))

    stats = payload.get("фабрики_операции", {}).get(factory, [])
    counts = {row["операция"]: row["количество"] for row in stats}
    for operation, subcategories in operations.items():
        counts.setdefault(operation, sum(sub.get("count", 0) for sub in subcategories))
    counts = {
        operation: count for operation, count in counts.items() if count > 0 and operation in operations
    }
    factory_total = next(
        (
            item["total"]
            for item in payload.get("фабрики", [])
            if item.get("id") == factory and "total" in item
        ),
        sum(counts.values()),
    )
    categories = {}
    for operation, subcategories in operations.items():
        if operation not in counts:
            continue
        total = counts[operation]
        for sub in subcategories:
            sub["share"] = round(sub.get("count", 0) / total * 100, 1) if total else 0
        categories[operation] = {
            "total": total,
            "percent": round(total / factory_total * 100, 1) if factory_total else 0,
            "total_subcategories": len(subcategories),
            "category_summary": f"Фабрика {factory}. Анализ обращений по операции «{operation}».",
            "subcategories": subcategories,
            "factory": factory,
        }
    return {
        "период_выгрузки": deepcopy(payload.get("период_выгрузки", {})),
        "обращения_по_категориям": {
            "строки": [
                {"глобальная_категория": operation, "количество": count}
                for operation, count in counts.items()
            ]
        },
        "отчет_для_команд": categories,
        "factory": factory,
    }
