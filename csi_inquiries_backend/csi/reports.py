"""Генерация отчётов CSI из месячных и годовых JSON."""

import glob
import io
import json
import os
import re
from collections import OrderedDict
from functools import lru_cache
from typing import Any, Dict, List, Optional

from settings import MONTHS, yyyy_mm_to_period_label

from .html import (
    _is_non_rating_csi_score,
    _is_span_period_label,
    _month_sort_key,
    create_html_report,
    create_multi_month_html_report,
)


def _dist_list_to_choice_dict(dist_list: Optional[List[Dict[str, Any]]]) -> Dict[str, float]:
    if not dist_list:
        return {}
    result: Dict[str, float] = {}
    for row in dist_list:
        if not isinstance(row, dict):
            continue
        option = str(row.get("option", "")).strip()
        if not option:
            continue
        try:
            result[option] = float(row.get("pct", 0))
        except (TypeError, ValueError):
            continue
    return result


def _normalize_rating_counts(counts: Optional[Dict[Any, Any]]) -> Dict[int, int]:
    """Приводит ключи к int — JSON v2 хранит их как строки, HTML ожидает числа."""
    if not counts:
        return {}
    normalized: Dict[int, int] = {}
    for star, count in counts.items():
        try:
            normalized[int(star)] = int(count)
        except (TypeError, ValueError):
            continue
    return normalized


def _rating_counts_from_distribution(dist_list: Optional[List[Dict[str, Any]]]) -> Dict[int, int]:
    counts: Dict[int, int] = {}
    if not dist_list:
        return counts
    for row in dist_list:
        if not isinstance(row, dict):
            continue
        star = row.get("star")
        count = row.get("count")
        if star is None or count is None:
            continue
        counts[int(star)] = int(count)
    return counts


def _comments_by_question_text(comments: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for item in comments or []:
        qtext = str(item.get("question_text") or "").strip()
        if not qtext or not str(item.get("comment") or "").strip():
            continue
        grouped.setdefault(qtext, []).append(item)
    return grouped


def _question_entry(text, kind, stats, analysis, comments):
    entry = {
        "question_text": text,
        "question_type": "choice" if kind == "open" else kind,
        "comments_total_count": int(stats.get("comments_total_count") or 0),
        "total_responses": int(stats.get("total_responses") or 0),
        "analysis_text": analysis.get("analysis_text") or "",
    }
    distribution = stats.get("distribution")
    if kind == "open":
        entry["suppress_choice_distribution"] = True
    elif kind == "rating" or stats.get("type") == "rating":
        counts = _normalize_rating_counts(stats.get("rating_score_counts"))
        entry["question_type"] = "rating"
        entry["rating_score_counts"] = counts or _rating_counts_from_distribution(distribution)
        entry["per_question_csi_scores"] = stats.get("per_question_csi_scores") or {}
    elif distribution:
        entry["choice_distribution"] = _dist_list_to_choice_dict(distribution)
    if text.strip() in comments:
        entry["comments"] = comments[text.strip()]
    return entry


def json_trigger_to_texts_dict(trigger: Dict[str, Any]) -> OrderedDict:
    """Совмещает статистику, текст анализа и комментарии по номеру или тексту вопроса."""
    texts_dict = OrderedDict()
    analyses = {}
    unnumbered_analyses = []
    for item in trigger.get("questions_analysis") or []:
        try:
            analyses[int(item.get("question_number"))] = item
        except (TypeError, ValueError):
            unnumbered_analyses.append(item)

    comments_map = _comments_by_question_text(trigger.get("comments") or [])
    first = trigger.get("first_question") or {}
    analysis = analyses.get(1, {})
    text = first.get("question_text") or analysis.get("question_text") or "Вопрос 1"
    kind = first.get("type") or analysis.get("type") or "rating"
    texts_dict[1] = _question_entry(text, kind, first, analysis, comments_map)

    additional = trigger.get("additional_questions") or []
    stats_by_text = {str(item.get("question_text") or "").strip(): item for item in additional}
    for number, analysis in sorted(analyses.items()):
        if number == 1:
            continue
        text = str(analysis.get("question_text") or f"Вопрос {number}").strip()
        texts_dict[number] = _question_entry(
            text, analysis.get("type") or "choice", stats_by_text.get(text, {}), analysis, comments_map
        )
    known_texts = {str(entry["question_text"]).strip() for entry in texts_dict.values()}
    next_qnum = max(texts_dict) + 1
    for stats in additional:
        text = str(stats.get("question_text") or "").strip()
        if text and text not in known_texts:
            texts_dict[next_qnum] = _question_entry(
                text, stats.get("type") or "choice", stats, {}, comments_map
            )
            known_texts.add(text)
            next_qnum += 1

    for analysis in unnumbered_analyses:
        qtext = str(analysis.get("question_text") or "").strip()
        match = next(
            (entry for entry in texts_dict.values() if entry["question_text"].strip() == qtext), None
        )
        if match is not None:
            if not match["analysis_text"].strip():
                match["analysis_text"] = analysis.get("analysis_text") or ""
            continue

        texts_dict[next_qnum] = _question_entry(
            qtext or f"Вопрос {next_qnum}",
            analysis.get("type") or "open",
            {"comments_total_count": len(comments_map.get(qtext, []))},
            analysis,
            comments_map,
        )
        next_qnum += 1

    return texts_dict


def _safe_filename(text: str) -> str:
    text = re.sub(r'[<>:"/\\|?*]+', "_", text)
    return text.replace(" ", "_")


_YEARLY_AGGREGATE_NAME = re.compile(
    r"^CSI_report_(\d{4})(?:_(?:ИиН|BRO|PFM|СИ)| (?:ИиН|BRO|PFM|СИ))?\.json$",
    re.IGNORECASE,
)


def _is_yearly_aggregate_path(path: str) -> bool:
    """CSI_report_2026.json и своды CSI_report_2026_ИиН/BRO/PFM/СИ.json."""
    return bool(_YEARLY_AGGREGATE_NAME.match(os.path.basename(path or "")))


def yearly_aggregate_json_path(json_dir: str, year: str) -> Optional[str]:
    """Сводный JSON года: BRO, ИиН, PFM или СИ — CSI_report_2026_<дивизион>.json."""
    year_token = str(year or "").strip()
    if not year_token:
        return None
    for name in (
        f"CSI_report_{year_token}_BRO.json",
        f"CSI_report_{year_token} BRO.json",
        f"CSI_report_{year_token}_ИиН.json",
        f"CSI_report_{year_token} ИиН.json",
        f"CSI_report_{year_token}_PFM.json",
        f"CSI_report_{year_token} PFM.json",
        f"CSI_report_{year_token}_СИ.json",
        f"CSI_report_{year_token} СИ.json",
        f"CSI_report_{year_token}.json",
    ):
        path = os.path.join(json_dir, name)
        if os.path.isfile(path):
            return path
    return None


def json_path_for_period_label(json_dir: str, period_label: str) -> Optional[str]:
    if not period_label:
        return None
    primary = os.path.join(json_dir, f"CSI_report_{_safe_filename(period_label)}.json")
    if os.path.isfile(primary):
        return primary
    pattern = os.path.join(json_dir, f"CSI_report_{_safe_filename(period_label)}*.json")
    matches = sorted(glob.glob(pattern))
    for path in matches:
        if " (" not in os.path.basename(path):
            return path
    return matches[0] if matches else None


def _file_index(path):
    stat = os.stat(path)
    return _read_index(str(path), stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=128)
def _read_index(path, _mtime_ns, _size):
    """Кэшируем только период и названия триггеров до следующего изменения файла."""
    with open(path, encoding="utf-8") as handle:
        report = json.load(handle)
    names = {
        item["trigger_id"]: str(item.get("trigger_name") or "").strip()
        for item in report.get("triggers") or []
        if isinstance(item.get("trigger_id"), int) and item["trigger_id"] > 0
    }
    return str(report.get("period") or "").strip(), names


def _period_label_from_json_path(json_path: str) -> str:
    return _file_index(json_path)[0]


def trigger_catalog(directory):
    """В календарь попадают только доступные для данного триггера периоды."""
    catalog = {}
    for path in sorted(directory.glob("CSI_report_*.json")):
        label, names = _file_index(path)
        aggregate = _YEARLY_AGGREGATE_NAME.fullmatch(path.name)
        if aggregate:
            year = aggregate.group(1)
            token = f"{year}-all"
            selected = yearly_aggregate_json_path(str(directory), year)
        else:
            month, _, year = label.partition(" ")
            if month not in MONTHS or not re.fullmatch(r"\d{4}", year):
                continue
            token = f"{year}-{MONTHS.index(month) + 1:02d}"
            selected = json_path_for_period_label(str(directory), label)
        if str(path) != selected:
            continue
        for trigger, name in names.items():
            periods = catalog.setdefault(trigger, {})
            periods[token] = name
    return [
        {
            "id": trigger,
            "name": next((periods[k] for k in sorted(periods, reverse=True) if periods[k]), ""),
            "periods": sorted(periods),
        }
        for trigger, periods in sorted(catalog.items())
    ]


def _periods_listed_in_report(json_path: str) -> List[str]:
    """Месяцы, которые сводный JSON перечисляет в поле periods."""
    with open(json_path, encoding="utf-8") as f:
        report = json.load(f)
    labels: List[str] = []
    for item in report.get("periods") or []:
        label = str(item or "").strip()
        if label and label not in labels:
            labels.append(label)
    return labels


def resolve_json_paths_for_period_type(
    json_dir: str,
    trigger_id: int,
    period_type: str,
) -> List[str]:
    """Сопоставляет period_type с фронта (2026-06, 2026-06,2026-07, 2026-all) с JSON-файлами."""
    period_type = (period_type or "").strip()
    if not period_type:
        raise ValueError("Не указан период анализа")
    if not os.path.isdir(json_dir):
        raise FileNotFoundError(f"Каталог JSON не найден: {json_dir}")

    year_all = re.match(r"^(\d{4})-all$", period_type)
    if year_all:
        year = year_all.group(1)
        paths: List[str] = []
        for path in _discover_json_paths(json_dir, trigger_id=trigger_id):
            label = _period_label_from_json_path(path)
            if label.endswith(f" {year}") and not _is_span_period_label(label):
                paths.append(path)
        aggregate_path = yearly_aggregate_json_path(json_dir, year)
        include_year = aggregate_path and _json_file_has_trigger(aggregate_path, trigger_id)
        if include_year:
            for label in _periods_listed_in_report(aggregate_path):
                if _is_span_period_label(label):
                    continue
                month_path = json_path_for_period_label(json_dir, label)
                if not month_path or month_path in paths or _is_yearly_aggregate_path(month_path):
                    continue
                if not _json_file_has_trigger(month_path, trigger_id):
                    continue
                paths.append(month_path)
        paths.sort(key=lambda p: _month_sort_key(_period_label_from_json_path(p)))
        if include_year:
            paths.append(aggregate_path)
        if not paths:
            raise FileNotFoundError(f"Нет JSON за {year} год для триггера {trigger_id} в {json_dir}")
        return paths

    by_month: Dict[str, str] = {}
    missing: List[str] = []
    for token in period_type.split(","):
        token = token.strip()
        if not token:
            continue
        if re.match(r"^\d{4}-all$", token):
            for path in resolve_json_paths_for_period_type(json_dir, trigger_id, token):
                by_month[_period_label_from_json_path(path)] = path
            continue
        label = yyyy_mm_to_period_label(token)
        if not label:
            missing.append(token)
            continue
        path = json_path_for_period_label(json_dir, label)
        if not path:
            missing.append(label)
            continue
        if not _json_file_has_trigger(path, trigger_id):
            missing.append(f"{label} (нет триггера {trigger_id})")
            continue
        by_month[label] = path

    if missing:
        raise FileNotFoundError("Нет JSON: " + ", ".join(missing))
    if not by_month:
        raise ValueError("Не удалось определить месяцы по period_type: " + period_type)

    return sorted(by_month.values(), key=lambda p: _month_sort_key(_period_label_from_json_path(p)))


def _json_file_has_trigger(json_path: str, trigger_id: int) -> bool:
    return trigger_id in _file_index(json_path)[1]


def _tab_period_label(json_path: str, period_label: str) -> str:
    if _is_yearly_aggregate_path(json_path) or _is_span_period_label(period_label):
        return "Весь год"
    return period_label


def suggested_html_filename_for_trigger_periods(
    trigger_id: int,
    json_paths: List[str],
) -> str:
    aggregate_paths = [path for path in json_paths if _is_yearly_aggregate_path(path)]
    if aggregate_paths:
        match = re.search(r"CSI_report_(\d{4})", os.path.basename(aggregate_paths[0]))
        year = match.group(1) if match else "all"
        return f"CSI_report_{trigger_id}_{year}.html"
    if len(json_paths) == 1:
        label = _period_label_from_json_path(json_paths[0])
        return f"CSI_report_{trigger_id}_{_safe_filename(label)}.html"
    first = _safe_filename(_period_label_from_json_path(json_paths[0]))
    last = _safe_filename(_period_label_from_json_path(json_paths[-1]))
    return f"CSI_report_{trigger_id}_{first}-{last}.html"


def build_standalone_html_from_platform_view(
    view: Dict[str, Any],
    filename_title: str = "CSI-отчет",
) -> str:
    """HTML для скачивания с темой и переключением периодов как на платформе."""
    from .html import (
        _asset,
        _cover_image_src,
        _csi_standalone_export_extras,
        _csi_standalone_export_script,
        _export_fonts,
        extract_report_styles_for_platform,
    )

    styles = extract_report_styles_for_platform(cover_src=_cover_image_src())
    extras = _csi_standalone_export_extras()
    theme = _asset("css/csi-report-theme.css")
    months = view.get("months") or []
    active_idx = view.get("active_tab_idx")
    if active_idx is None:
        active_idx = max(len(months) - 1, 0)
    subtitle_html = view.get("report_subtitle_html") or ""
    has_hero_meta = any(str(month.get("meta_html") or "").strip() for month in months)

    tabs_html = ""
    if months:
        buttons = []
        for idx, month in enumerate(months):
            active = " is-active" if idx == active_idx else ""
            selected = "true" if idx == active_idx else "false"
            label = (
                str(month.get("period") or f"Период {idx + 1}").replace("&", "&amp;").replace("<", "&lt;")
            )
            buttons.append(
                f'<button type="button" class="obr-report-period-tab{active}" '
                f'data-tab-idx="{idx}" role="tab" aria-selected="{selected}">'
                f"{label}</button>"
            )
        tabs_html = (
            '<div id="csi-report-tabs-wrap">'
            '<div class="obr-report-tabs-row">'
            f'<div id="csi-report-period-tabs" class="obr-report-period-tabs" role="tablist" aria-label="Периоды отчёта CSI">'
            f"{''.join(buttons)}</div></div></div>"
        )

    hero_class = "csi-report-hero-shell has-meta-panes" if has_hero_meta else "csi-report-hero-shell"
    meta_html = ""
    if has_hero_meta:
        panes = []
        for idx, month in enumerate(months):
            active = " is-active" if idx == active_idx else ""
            panes.append(
                f'<div class="csi-report-meta-pane{active}" data-tab-idx="{idx}">'
                f"{month.get('meta_html') or ''}</div>"
            )
        meta_html = f'<div class="csi-report-meta-panes">{"".join(panes)}</div>'

    bodies = []
    for idx, month in enumerate(months):
        active = " is-active" if idx == active_idx else ""
        bodies.append(
            f'<div class="csi-report-tab-pane{active}" data-tab-idx="{idx}" role="tabpanel">'
            f"{month.get('body_html') or ''}</div>"
        )

    title = filename_title.replace("<", "").replace(".html", "")
    html = (
        '<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{title}</title>"
        "</head>"
        '<body style="margin:0;background:#0C1118;">'
        '<div id="csi-platform-report-root" class="csi-platform-report-root"><div class="page">'
        f'<div class="{hero_class}">'
        '<div class="hero-branding">'
        '<h1 class="report-main-title">CSI-отчет</h1>'
        f'<p class="report-subtitle">{subtitle_html}</p>'
        "</div>"
        f"{tabs_html}"
        f"{meta_html}"
        "</div>"
        f"{''.join(bodies)}"
        "</div></div>"
        f"<style>{_export_fonts()}\n{styles}\n{extras}\n{theme}</style>"
        f"<script>{_csi_standalone_export_script()}</script>"
        "</body></html>"
    )
    return html


def build_platform_csi_view_payload(
    trigger_id: int,
    json_paths: List[str],
) -> Dict[str, Any]:
    """Разметка и стили отчёта для нативного показа на платформе (те же шаблоны, что HTML)."""
    from .html import (
        _build_month_report_parts,
        _render_month_main_html,
        _render_month_meta_html,
        extract_report_styles_for_platform,
    )

    resolved_json_dir = os.path.dirname(json_paths[0])
    dynamics_csi_scores = _collect_yearly_csi_scores(resolved_json_dir, trigger_id=trigger_id)
    question_score_history = _collect_question_monthly_scores(
        resolved_json_dir,
        trigger_id=trigger_id,
    )

    month_parts_list: List[Dict[str, Any]] = []
    for idx, json_path in enumerate(json_paths):
        with open(json_path, encoding="utf-8") as f:
            report = json.load(f)
        trigger = _find_trigger(report, trigger_id=trigger_id)
        payload = _trigger_month_payload(report, trigger)
        _apply_question_score_history(
            payload["texts_dict"],
            question_score_history,
            payload.get("period_label"),
        )
        payload["dynamics_csi_scores"] = dynamics_csi_scores
        parts = _build_month_report_parts(
            payload["texts_dict"],
            csi_scores=payload.get("csi_scores"),
            dynamics_csi_scores=payload.get("dynamics_csi_scores"),
            trigger_id=payload.get("trigger_id"),
            trigger_name=payload.get("trigger_name"),
            period_label=payload.get("period_label"),
            time_option=payload.get("time_option", "month"),
            report_question_routing=payload.get("report_question_routing"),
            is_non_rating_survey=payload.get("is_non_rating_survey"),
            pane_suffix=str(idx) if len(json_paths) > 1 else "",
        )
        month_parts_list.append(parts)

    styles = extract_report_styles_for_platform()
    active_idx = len(month_parts_list) - 1
    months: List[Dict[str, Any]] = []
    for idx, parts in enumerate(month_parts_list):
        months.append(
            {
                "period": _tab_period_label(json_paths[idx], parts["period_label"]),
                "tab_idx": idx,
                "meta_html": _render_month_meta_html(parts),
                "body_html": _render_month_main_html(parts),
            }
        )
    return {
        "mode": "multi",
        "report_subtitle": month_parts_list[0]["report_subtitle"],
        "report_subtitle_html": month_parts_list[0]["report_subtitle_html"],
        "active_tab_idx": active_idx,
        "months": months,
        "styles": styles,
    }


def build_json_api_payload_for_trigger_periods(
    trigger_id: int,
    period_type: str,
    json_paths: List[str],
) -> Dict[str, Any]:
    """Данные для просмотра отчёта на платформе (без сборки HTML)."""
    resolved_json_dir = os.path.dirname(json_paths[0])
    months: List[Dict[str, Any]] = []
    for json_path in json_paths:
        with open(json_path, encoding="utf-8") as f:
            report = json.load(f)
        trigger = _find_trigger(report, trigger_id=trigger_id)
        months.append(
            {
                "period": str(report.get("period") or trigger.get("period") or "").strip(),
                "source_file": os.path.basename(json_path),
                "trigger": trigger,
            }
        )
    dynamics_csi_scores = _collect_yearly_csi_scores(resolved_json_dir, trigger_id=trigger_id)
    trigger_name = ""
    if months:
        trigger_name = str(months[-1]["trigger"].get("trigger_name") or "").strip()
    return {
        "trigger_id": trigger_id,
        "trigger_name": trigger_name,
        "period_type": period_type,
        "months": months,
        "dynamics_csi_scores": dynamics_csi_scores,
    }


def _find_trigger(report, trigger_id):
    for trigger in report.get("triggers") or []:
        if trigger.get("trigger_id") == trigger_id:
            return trigger
    raise ValueError(f"Триггер {trigger_id} не найден в {report.get('period') or 'отчёте'}")


def _trigger_month_payload(
    report: Dict[str, Any],
    trigger: Dict[str, Any],
) -> Dict[str, Any]:
    texts_dict = json_trigger_to_texts_dict(trigger)
    kpi = trigger.get("kpi") or {}
    month_label = report.get("period") or trigger.get("period")
    return {
        "texts_dict": texts_dict,
        "csi_scores": trigger.get("csi_scores") or {},
        "trigger_id": trigger.get("trigger_id"),
        "trigger_name": trigger.get("trigger_name"),
        "time_option": trigger.get("time_option") or "month",
        "report_question_routing": trigger.get("report_question_routing"),
        "is_non_rating_survey": _is_non_rating_csi_score(kpi.get("csi_score")),
        "month_label": month_label,
        "period_label": month_label,
    }


def _collect_month_payloads_from_json_paths(
    json_paths: List[str],
    trigger_id: int,
) -> List[Dict[str, Any]]:
    by_month: Dict[str, Dict[str, Any]] = {}
    for json_path in json_paths:
        with open(json_path, encoding="utf-8") as f:
            report = json.load(f)
        trigger = _find_trigger(report, trigger_id=trigger_id)
        payload = _trigger_month_payload(report, trigger)
        month_key = str(payload.get("month_label") or os.path.basename(json_path))
        by_month[month_key] = payload
    payloads = list(by_month.values())
    payloads.sort(key=lambda item: _month_sort_key(str(item.get("month_label") or "")))
    return payloads


def _collect_yearly_csi_scores(
    json_dir: str,
    trigger_id: int,
) -> Dict[str, str]:
    """Собирает динамику CSI за год из всех помесячных JSON в каталоге."""
    paths = _discover_json_paths(json_dir, trigger_id=trigger_id)
    merged: Dict[str, str] = {}
    for path in paths:
        with open(path, encoding="utf-8") as f:
            report = json.load(f)
        trigger = _find_trigger(report, trigger_id=trigger_id)
        kpi = trigger.get("kpi") or {}
        if _is_non_rating_csi_score(kpi.get("csi_score")):
            continue
        month_label = str(report.get("period") or trigger.get("period") or "").strip()
        if not month_label:
            continue
        csi_scores = trigger.get("csi_scores") or {}
        score_raw = None
        if month_label in csi_scores:
            score_raw = csi_scores[month_label]
        elif len(csi_scores) == 1:
            score_raw = next(iter(csi_scores.values()))
        else:
            target = month_label
            for key, value in csi_scores.items():
                if str(key).strip() == target:
                    score_raw = value
                    break
        if score_raw:
            merged[month_label] = str(score_raw)
    return dict(
        sorted(merged.items(), key=lambda item: _month_sort_key(item[0])),
    )


def _question_month_score_raw(question: Dict[str, Any], month_label: str) -> Optional[str]:
    """Оценка вопроса за месяц в том же виде, что per_question_csi_scores."""
    scores = question.get("per_question_csi_scores") or {}
    if isinstance(scores, dict):
        if month_label in scores and scores[month_label]:
            return str(scores[month_label])
        target = str(month_label).strip()
        for key, value in scores.items():
            if str(key).strip() == target and value:
                return str(value)
        if len(scores) == 1:
            value = next(iter(scores.values()))
            if value:
                return str(value)
    avg = question.get("avg_score")
    if avg is None:
        return None
    try:
        avg_value = float(avg)
    except (TypeError, ValueError):
        return None
    try:
        count = int(question.get("total_responses") or 0)
    except (TypeError, ValueError):
        count = 0
    if count:
        return f"{avg_value:.2f} (Количество оценок: {count})"
    return f"{avg_value:.2f}"


def _iter_rating_questions(trigger: Dict[str, Any]):
    first = trigger.get("first_question") or {}
    if first.get("type") == "rating" or first.get("per_question_csi_scores"):
        yield first
    for question in trigger.get("additional_questions") or []:
        if question.get("type") == "rating" or question.get("per_question_csi_scores"):
            yield question


def _collect_question_monthly_scores(
    json_dir: str,
    trigger_id: int,
) -> Dict[str, Dict[str, str]]:
    """История средней оценки каждого вопроса по всем месяцам в каталоге."""
    paths = _discover_json_paths(json_dir, trigger_id=trigger_id)
    history: Dict[str, Dict[str, str]] = {}
    for path in paths:
        with open(path, encoding="utf-8") as f:
            report = json.load(f)
        trigger = _find_trigger(report, trigger_id=trigger_id)
        month_label = str(report.get("period") or trigger.get("period") or "").strip()
        if not month_label:
            continue
        for question in _iter_rating_questions(trigger):
            question_text = str(question.get("question_text") or "").strip()
            raw = _question_month_score_raw(question, month_label)
            if not question_text or not raw:
                continue
            history.setdefault(question_text, {})[month_label] = raw
    return history


def _apply_question_score_history(
    texts_dict: OrderedDict,
    history: Dict[str, Dict[str, str]],
    through_period: Optional[str],
) -> None:
    """Подставляет в вопросы все месяцы до текущего периода включительно."""
    if not history:
        return
    if through_period and _is_span_period_label(through_period):
        through_key = None
    else:
        through_key = _month_sort_key(str(through_period)) if through_period else None
    for data in texts_dict.values():
        if not isinstance(data, dict) or data.get("question_type") != "rating":
            continue
        question_text = str(data.get("question_text") or "").strip()
        series = history.get(question_text) or {}
        if not series:
            continue
        filtered: Dict[str, str] = {}
        for month_label, raw in series.items():
            if through_key is not None and _month_sort_key(month_label) > through_key:
                continue
            filtered[month_label] = raw
        if filtered:
            data["per_question_csi_scores"] = dict(
                sorted(filtered.items(), key=lambda item: _month_sort_key(item[0])),
            )


def _discover_json_paths(json_dir: str, trigger_id: int) -> List[str]:
    paths = []
    for path in sorted(glob.glob(os.path.join(json_dir, "CSI_report_*.json"))):
        if _is_yearly_aggregate_path(path):
            continue
        if _json_file_has_trigger(path, trigger_id):
            paths.append(path)
    return paths


def build_html_buffer_from_json_reports(
    json_paths: List[str], trigger_id: int, embed_cover: bool = True
) -> io.BytesIO:
    month_payloads = _collect_month_payloads_from_json_paths(
        json_paths,
        trigger_id=trigger_id,
    )
    json_dir = os.path.dirname(os.path.abspath(json_paths[0]))
    question_score_history = _collect_question_monthly_scores(
        json_dir,
        trigger_id=trigger_id,
    )
    for payload in month_payloads:
        _apply_question_score_history(
            payload["texts_dict"],
            question_score_history,
            payload.get("period_label"),
        )
    dynamics_csi_scores = _collect_yearly_csi_scores(
        json_dir,
        trigger_id=trigger_id,
    )
    for payload in month_payloads:
        payload["dynamics_csi_scores"] = dynamics_csi_scores

    if len(month_payloads) == 1:
        item = month_payloads[0]
        return create_html_report(
            item["texts_dict"],
            csi_scores=item.get("csi_scores"),
            dynamics_csi_scores=item.get("dynamics_csi_scores"),
            trigger_id=item.get("trigger_id"),
            trigger_name=item.get("trigger_name"),
            period_label=item.get("period_label"),
            time_option=item.get("time_option", "month"),
            report_question_routing=item.get("report_question_routing"),
            is_non_rating_survey=item.get("is_non_rating_survey"),
            embed_cover=embed_cover,
        )
    return create_multi_month_html_report(month_payloads, embed_cover=embed_cover)
