"""Показатели, графики и HTML-отчёты CSI."""

from __future__ import annotations

import base64
import html
import os
import re
from collections import OrderedDict
from datetime import datetime
from functools import lru_cache
from io import BytesIO
from typing import Any, Dict, List, Optional, Tuple

from settings import MONTHS, ROOT, yyyy_mm_to_period_label

MONTH_ORDER = {name: i for i, name in enumerate(MONTHS, 1)}
ENGLISH_MONTH_ORDER = {
    "January": 1,
    "February": 2,
    "March": 3,
    "April": 4,
    "May": 5,
    "June": 6,
    "July": 7,
    "August": 8,
    "September": 9,
    "October": 10,
    "November": 11,
    "December": 12,
}
MONTH_ABBR_RU = {
    "Январь": "Янв",
    "Февраль": "Фев",
    "Март": "Мар",
    "Апрель": "Апр",
    "Май": "Май",
    "Июнь": "Июн",
    "Июль": "Июл",
    "Август": "Авг",
    "Сентябрь": "Сен",
    "Октябрь": "Окт",
    "Ноябрь": "Ноя",
    "Декабрь": "Дек",
}
MONTH_DATIVE = {
    "Январь": "январю",
    "Февраль": "февралю",
    "Март": "марту",
    "Апрель": "апрелю",
    "Май": "маю",
    "Июнь": "июню",
    "Июль": "июлю",
    "Август": "августу",
    "Сентябрь": "сентябрю",
    "Октябрь": "октябрю",
    "Ноябрь": "ноябрю",
    "Декабрь": "декабрю",
}

STAR_COLORS = {
    5: "#4FCA65",
    4: "#4FCA65",
    3: "#f5b942",
    2: "#ff8c42",
    1: "#ff4d5a",
}

SEVERITY_BY_FREQ = (
    (15, "Критично", "critical"),
    (5, "Высокое", "high"),
    (0, "Среднее", "medium"),
)


def _esc(value: Any) -> str:
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def _parse_score_entry(raw: str) -> Tuple[Optional[float], int]:
    if not raw:
        return None, 0
    score_match = re.search(r"([\d]+(?:[.,]\d+)?)", str(raw))
    count_match = re.search(r"Количество оценок:\s*(\d+)", str(raw))
    score = float(score_match.group(1).replace(",", ".")) if score_match else None
    count = int(count_match.group(1)) if count_match else 0
    return score, count


def _normalize_month_label(label: str) -> str:
    """Очищает ключ CSI от префиксов «Оценка за месяц (…)»."""
    clean = str(label).strip()
    clean = re.sub(r"^Оценка за (?:месяц|прошлый месяц)\s*\(", "", clean, flags=re.I)
    clean = clean.rstrip(")").strip()
    if clean.lower().startswith("оценка"):
        m = re.search(r"\(([^)]+)\)", str(label))
        if m:
            clean = m.group(1).strip()
    return clean


def _is_span_period_label(label: str) -> bool:
    """Диапазон вроде «Январь 2026 — Сентябрь 2026», а не один месяц."""
    text = str(label or "")
    return "—" in text or " – " in text or " - " in text


def _month_sort_key(label: str) -> Tuple[int, int]:
    clean = _normalize_month_label(label)
    parts = clean.split()
    if len(parts) >= 2 and not _is_span_period_label(clean):
        month_name, year_str = parts[0], parts[1]
        try:
            year = int(year_str)
        except ValueError:
            year = 9999
        if month_name in MONTH_ORDER:
            return (year, MONTH_ORDER[month_name])
        if month_name in ENGLISH_MONTH_ORDER:
            return (year, ENGLISH_MONTH_ORDER[month_name])
    return (9999, 99)


def _axis_month_label(label: str) -> str:
    """Подпись месяца для оси графика: «Май 26»."""
    clean = _normalize_month_label(label)
    parts = clean.split()
    if len(parts) >= 2:
        month_name, year_str = parts[0], parts[1]
        try:
            year_short = str(int(year_str))[-2:]
        except ValueError:
            year_short = year_str[-2:] if len(year_str) >= 2 else year_str
        if month_name in MONTH_ABBR_RU:
            return f"{MONTH_ABBR_RU[month_name]} {year_short}"
        if month_name in ENGLISH_MONTH_ORDER:
            ru_name = next(
                (ru for ru, n in MONTH_ORDER.items() if n == ENGLISH_MONTH_ORDER[month_name]),
                month_name[:3],
            )
            return f"{MONTH_ABBR_RU.get(ru_name, month_name[:3])} {year_short}"
        return f"{month_name[:3]} {year_short}"
    return clean[:14] if len(clean) > 14 else clean


def _parse_csi_series(csi_scores: Optional[Dict[str, str]]) -> List[Dict[str, Any]]:
    if not csi_scores:
        return []
    items = []
    for label, raw in csi_scores.items():
        if "общая оценка" in str(label).lower():
            continue
        clean_label = _normalize_month_label(label)
        score, count = _parse_score_entry(raw)
        if score is None:
            continue
        axis_label = _axis_month_label(clean_label)
        items.append(
            {
                "label": clean_label,
                "short": axis_label,
                "axis": axis_label,
                "score": score,
                "count": count,
            }
        )
    items.sort(key=lambda x: _month_sort_key(x["label"]))
    return items


def _previous_month_reference(label: str) -> str:
    """Подпись «к апрелю 2026» для сравнения с предыдущим месяцем."""
    clean = _normalize_month_label(label)
    parts = clean.split()
    if len(parts) < 2:
        return f"к {_esc(clean)}"
    month_name, year = parts[0], parts[1]
    if month_name in MONTH_DATIVE:
        dative = MONTH_DATIVE[month_name]
    elif month_name in ENGLISH_MONTH_ORDER:
        ru_month = next(
            (ru for ru, n in MONTH_ORDER.items() if n == ENGLISH_MONTH_ORDER[month_name]),
            month_name,
        )
        dative = MONTH_DATIVE.get(ru_month, month_name.lower())
    else:
        dative = month_name.lower()
    return f"к {dative} {year}"


def _csi_point_delta_metrics(
    prev_score: Optional[float],
    curr_score: Optional[float],
    ref_label: str,
) -> Optional[Dict[str, str]]:
    """Метрики MoM для CSI: изменение в пунктах и подпись к предыдущему месяцу."""
    if prev_score is None or curr_score is None:
        return None
    delta = curr_score - prev_score
    if delta > 0.005:
        tone = "csi-score-delta-up"
        arrow = "↑"
        value = f"+{delta:.2f}"
    elif delta < -0.005:
        tone = "csi-score-delta-down"
        arrow = "↓"
        value = f"{delta:.2f}"
    else:
        tone = "csi-score-delta-flat"
        arrow = "→"
        value = "0.00"
    return {
        "tone": tone,
        "arrow": arrow,
        "value": value,
        "ref": _previous_month_reference(ref_label),
    }


def _csi_mom_metrics(series: List[Dict[str, Any]]) -> Optional[Dict[str, str]]:
    """Метрики MoM для CSI: изменение в пунктах и подпись к предыдущему месяцу."""
    if len(series) < 2:
        return None
    return _csi_point_delta_metrics(
        series[-2].get("score"),
        series[-1].get("score"),
        series[-2]["label"],
    )


def _csi_mom_delta_html(series: List[Dict[str, Any]]) -> str:
    """Изменение CSI в пунктах к предыдущему месяцу (блок под цифрой на графиках)."""
    metrics = _csi_mom_metrics(series)
    if not metrics:
        return ""
    return (
        f'<div class="csi-score-delta {metrics["tone"]}">'
        f'<span class="csi-score-delta-value">{metrics["arrow"]} {metrics["value"]}</span>'
        f'<span class="csi-score-delta-ref">{_esc(metrics["ref"])}</span>'
        f"</div>"
    )


def _series_index_for_month(
    series: List[Dict[str, Any]],
    month_label: Optional[str],
) -> Optional[int]:
    if not series or not month_label:
        return len(series) - 1 if series else None
    if _is_span_period_label(month_label):
        return None
    target = _normalize_month_label(str(month_label))
    for idx, item in enumerate(series):
        if _normalize_month_label(str(item.get("label") or "")) == target:
            return idx
    return len(series) - 1 if series else None


def _score_from_series_for_month(
    series: List[Dict[str, Any]],
    month_label: Optional[str],
    fallback: Optional[float] = None,
) -> Optional[float]:
    idx = _series_index_for_month(series, month_label)
    if idx is None:
        return fallback
    score = series[idx].get("score")
    return score if score is not None else fallback


def _csi_mom_metrics_for_month(
    series: List[Dict[str, Any]],
    month_label: Optional[str],
) -> Optional[Dict[str, str]]:
    if len(series) < 2:
        return None
    idx = _series_index_for_month(series, month_label)
    if idx is None or idx < 1:
        return None
    return _csi_point_delta_metrics(
        series[idx - 1].get("score"),
        series[idx].get("score"),
        series[idx - 1]["label"],
    )


def _csi_mom_delta_html_for_month(
    series: List[Dict[str, Any]],
    month_label: Optional[str],
) -> str:
    metrics = _csi_mom_metrics_for_month(series, month_label)
    if not metrics:
        return ""
    return (
        f'<div class="csi-score-delta {metrics["tone"]}">'
        f'<span class="csi-score-delta-value">{metrics["arrow"]} {metrics["value"]}</span>'
        f'<span class="csi-score-delta-ref">{_esc(metrics["ref"])}</span>'
        f"</div>"
    )


def _month_labels_from_csi_scores(csi_scores: Optional[Dict[str, str]]) -> List[str]:
    if not csi_scores:
        return []
    labels: List[str] = []
    for key in csi_scores:
        if "общая оценка" in str(key).lower():
            continue
        clean = _normalize_month_label(str(key))
        if not clean or clean.lower().startswith("оценка"):
            continue
        if _month_sort_key(clean) == (9999, 99):
            continue
        labels.append(clean)
    unique = sorted(set(labels), key=_month_sort_key)
    return unique


def _month_labels_from_time_option(time_option: Optional[str]) -> List[str]:
    if not time_option:
        return []
    opt = str(time_option).strip().lower()
    year_all = re.match(r"^(\d{4})-(?:all|year)$", opt)
    if year_all:
        y = year_all.group(1)
        return [f"Январь {y}", f"Декабрь {y}"]
    if "," in opt:
        parts = [p.strip() for p in opt.split(",") if re.match(r"^\d{4}-\d{2}$", p.strip())]
        labels = [yyyy_mm_to_period_label(p) for p in parts]
        return sorted({lb for lb in labels if lb}, key=_month_sort_key)
    single = yyyy_mm_to_period_label(opt)
    if single:
        return [single]
    if opt in ("current", "previous", "all"):
        return []
    return []


def build_period_label(
    csi_scores: Optional[Dict[str, str]] = None,
    time_option: Optional[str] = None,
) -> str:
    """Подпись периода: один месяц или диапазон «Январь 2026 — Май 2026»."""
    months = _month_labels_from_csi_scores(csi_scores)
    if not months:
        months = _month_labels_from_time_option(time_option)
    if not months:
        return "Отчётный период"
    if len(months) == 1:
        return months[0]
    first, last = months[0], months[-1]
    if first == last:
        return first
    return f"{first} — {last}"


def _get_question_key_and_data(
    texts_dict: OrderedDict,
    question_number: Optional[Any],
) -> Tuple[Optional[Any], Optional[Dict[str, Any]]]:
    """Данные вопроса по номеру (int/str)."""
    if question_number is None:
        return None, None
    if question_number in texts_dict and isinstance(texts_dict[question_number], dict):
        return question_number, texts_dict[question_number]
    try:
        qn = int(question_number)
        if qn in texts_dict and isinstance(texts_dict[qn], dict):
            return qn, texts_dict[qn]
    except (TypeError, ValueError):
        pass
    return None, None


def _problems_with_question(
    texts_dict: OrderedDict, qnum: Any, data: Dict[str, Any]
) -> List[Dict[str, Any]]:
    problems = _parse_problems(data.get("analysis_text"))
    for prob in problems:
        prob["question"] = qnum
    return problems


def _problems_from_any_available_question(
    texts_dict: OrderedDict,
    *,
    prefer_improvement: bool = False,
) -> List[Dict[str, Any]]:
    """Если маршрутный номер не попал в JSON, берём вопрос, где анализ уже есть."""
    candidates: List[Tuple[Any, List[Dict[str, Any]], str]] = []
    for key, data in texts_dict.items():
        if not isinstance(data, dict):
            continue
        problems = _problems_with_question(texts_dict, key, data)
        if not problems:
            continue
        candidates.append((key, problems, str(data.get("question_text") or "").lower()))
    if not candidates:
        return []
    if prefer_improvement:
        for _, problems, text in candidates:
            if any(marker in text for marker in ("улучш", "недовол", "пожелан", "что нам")):
                return problems
    return candidates[0][1]


def _problems_from_question(
    texts_dict: OrderedDict,
    question_number: Optional[Any],
) -> List[Dict[str, Any]]:
    """Проблемы из анализа комментариев указанного вопроса."""
    qnum, data = _get_question_key_and_data(texts_dict, question_number)
    if not data:
        return []
    problems = _parse_problems(data.get("analysis_text"))
    for prob in problems:
        prob["question"] = qnum
    return problems


def _get_first_question_key_and_data(
    texts_dict: OrderedDict,
) -> Tuple[Optional[Any], Optional[Dict[str, Any]]]:
    """Первый вопрос анкеты: question_number=1 или первый rating-вопрос."""
    if 1 in texts_dict and isinstance(texts_dict[1], dict):
        return 1, texts_dict[1]
    return _first_rating_question(texts_dict)


def _get_last_question_key_and_data(
    texts_dict: OrderedDict,
) -> Tuple[Optional[Any], Optional[Dict[str, Any]]]:
    """Последний вопрос анкеты по максимальному номеру question_number."""
    items = [(qnum, data) for qnum, data in texts_dict.items() if isinstance(data, dict)]
    if not items:
        return None, None
    numeric_items = []
    for qnum, data in items:
        try:
            numeric_items.append((int(qnum), qnum, data))
        except (TypeError, ValueError):
            continue
    if numeric_items:
        _, qnum, data = max(numeric_items, key=lambda x: x[0])
        return qnum, data
    return items[-1]


def _first_rating_question(texts_dict: OrderedDict) -> Tuple[Optional[int], Optional[Dict[str, Any]]]:
    for qnum, data in texts_dict.items():
        if isinstance(data, dict) and data.get("question_type") == "rating":
            return qnum, data
    if 1 in texts_dict and isinstance(texts_dict[1], dict):
        return 1, texts_dict[1]
    return None, None


def _is_rating_survey(texts_dict: OrderedDict) -> bool:
    """Нерейтинговый опрос (choice/open на Q1) — без блока «Распределение оценок»."""
    _, first_data = _get_first_question_key_and_data(texts_dict)
    if not isinstance(first_data, dict):
        return False
    return first_data.get("question_type") == "rating"


def _rating_count_value(rating_counts: Dict[Any, int], star: int) -> int:
    """Читает счётчик оценки: ключи в данных могут быть int или str."""
    if star in rating_counts:
        return int(rating_counts[star])
    if str(star) in rating_counts:
        return int(rating_counts[str(star)])
    return 0


def _rating_distribution(rating_counts: Dict[int, int]) -> List[Dict[str, Any]]:
    total = sum(int(v) for v in rating_counts.values()) or 1
    rows = []
    for star in range(5, 0, -1):
        cnt = _rating_count_value(rating_counts, star)
        rows.append(
            {
                "star": star,
                "count": cnt,
                "pct": cnt / total * 100,
                "color": STAR_COLORS[star],
            }
        )
    return rows


def _avg_from_counts(rating_counts: Dict[int, int]) -> Optional[float]:
    total = sum(rating_counts.values())
    if not total:
        return None
    weighted = sum(int(star) * int(cnt) for star, cnt in rating_counts.items())
    return weighted / total


def _mode_rating(rating_counts: Dict[int, int]) -> Tuple[Optional[int], int, float]:
    if not rating_counts:
        return None, 0, 0.0
    total = sum(int(v) for v in rating_counts.values()) or 1
    star = max(rating_counts, key=lambda k: rating_counts[k])
    cnt = int(rating_counts[star])
    return int(star), cnt, cnt / total * 100


def _clean_problem_title(title: str) -> str:
    """Убирает из названия проблемы служебные хвосты «Частота: …» и лишние пробелы."""
    if not title:
        return ""
    t = str(title).strip()
    t = re.sub(r"\|\s*Частота:.*$", "", t, flags=re.I).strip()
    t = re.sub(
        r"\s+Частота:\s*(?:Высокая|Средняя|Низкая|высокая|средняя|низкая)\s*\([^)]*\)\s*",
        " ",
        t,
        flags=re.I,
    )
    t = re.sub(r"\s+Частота:\s*\d+(?:[.,]\d+)?\s*%\)?\s*", " ", t, flags=re.I)
    t = re.sub(r"\s+Частота:\s*~?\d+(?:[.,]\d+)?\s*%\)?\s*", " ", t, flags=re.I)
    t = re.sub(r"\s+Частота:\s*[^|]+$", "", t, flags=re.I)
    t = re.sub(r"^\[(.+)\]$", r"\1", t.strip())
    t = re.sub(r"\s{2,}", " ", t).strip(" |-")
    return t


def _is_skipped_problem_title(title: str) -> bool:
    cleaned = _clean_problem_title(title).lower()
    if not cleaned:
        return True
    if re.search(r"аналитический\s+отч", cleaned, re.I):
        return True
    return False


def _is_invalid_problem_section_start(line: str) -> bool:
    clean = re.sub(r"^[\s\-–—#•*]+", "", line.strip())
    return bool(re.search(r"^(?:Описание:|Основные жалобы:|\*\*Описание|\*\*Основные)", clean, re.I))


def _clean_quote_bullet(text: str) -> str:
    t = re.sub(r"^[\s•\-–—#]+", "", str(text or "").strip())
    t = re.sub(r"\*\*", "", t)
    t = re.sub(r'^[«"\'](.+)[»"\']$', r"\1", t.strip())
    return t.strip()


def _is_misc_bullet(text: str) -> bool:
    clean = _clean_quote_bullet(text)
    if not clean:
        return True
    if re.search(r"^#{1,6}\s", clean):
        return True
    if re.search(r"^[-—–]{2,}\s*$", clean):
        return True
    if re.search(r"^прочие\s+замечан", clean, re.I):
        return True
    if re.search(r"^\(?менее\s+\d+\s*%\)?", clean, re.I):
        return True
    if re.search(r"^(?:топ[-\s]?5|аналитический\s+отч)", clean, re.I):
        return True
    # Короткий заголовок темы без признаков цитаты
    if len(clean) < 25 and not re.search(r'[.!?…»"]', clean):
        words = clean.split()
        if len(words) <= 5 and clean[0].isupper() and '"' not in text and "«" not in text:
            return True
    return False


def _is_problem_section_end(line: str) -> bool:
    clean = re.sub(r"^[\s\-–—#•*]+", "", line.strip())
    if re.search(r"^[-—–]{3,}\s*$", clean):
        return True
    if re.search(r"^#{1,6}\s*прочие\s+замечан", clean, re.I):
        return True
    if re.search(r"^прочие\s+замечан", clean, re.I):
        return True
    return False


def _filter_valid_bullets(bullets: List[str]) -> List[str]:
    return [_clean_quote_bullet(b) for b in bullets if not _is_misc_bullet(b)]


def _parse_problems(analysis_text: Optional[str]) -> List[Dict[str, Any]]:
    if not analysis_text or not str(analysis_text).strip():
        return []
    parts = str(analysis_text).split("$$$")
    problems = []
    for part in parts:
        chunk = part.strip()
        if not chunk:
            continue
        lines = [ln.strip() for ln in chunk.split("\n") if ln.strip()]
        if not lines:
            continue
        title_line = re.sub(r"^[\s\-–—#•]+", "", lines[0])
        title_line = title_line.replace("|", " ").strip()
        if _is_invalid_problem_section_start(title_line):
            continue
        freq = None
        freq_match = re.search(r"(\d+(?:[.,]\d+)?)\s*%", title_line)
        if freq_match:
            freq = float(freq_match.group(1).replace(",", "."))
        title = _clean_problem_title(title_line)
        if _is_skipped_problem_title(title):
            continue
        description = ""
        bullets: List[str] = []
        for ln in lines[1:]:
            if _is_problem_section_end(ln):
                break
            clean = re.sub(r"^[\s•\-–—#]+", "", ln)
            clean = re.sub(r"\*\*", "", clean)
            if re.search(r"^Описание:", clean, re.I):
                description = re.sub(r"^Описание:\s*", "", clean, flags=re.I).strip()
            elif re.search(r"^Основные жалобы:", clean, re.I):
                continue
            elif clean and not _is_misc_bullet(clean):
                bullets.append(clean)
        if not description and bullets:
            first = _clean_quote_bullet(bullets[0])
            if not _is_misc_bullet(first):
                description = first
                bullets = bullets[1:]
        bullets = _filter_valid_bullets(bullets)
        severity_label, severity_class = SEVERITY_BY_FREQ[-1][1], SEVERITY_BY_FREQ[-1][2]
        if freq is not None:
            for threshold, label, css in SEVERITY_BY_FREQ:
                if freq >= threshold:
                    severity_label, severity_class = label, css
                    break
        problems.append(
            {
                "title": title or "Проблема",
                "freq": freq,
                "description": description,
                "bullets": bullets[:8],
                "severity_label": severity_label,
                "severity_class": severity_class,
            }
        )
    problems.sort(key=lambda p: (p["freq"] is None, -(p["freq"] or 0)))
    return problems


def _build_drivers(problems: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Драйверы улучшения из анализа комментариев выбранного вопроса."""
    drivers: List[Dict[str, Any]] = []
    for prob in problems:
        if _is_skipped_problem_title(prob.get("title", "")):
            continue
        title = prob["title"]
        pct = prob.get("freq")
        if pct is None:
            continue
        drivers.append(
            {
                "name": title,
                "pct": f"{pct:.0f}%",
            }
        )
        if len(drivers) >= 6:
            break
    return drivers


def _driver_share_chart(pct_text: str) -> str:
    """Доля драйвера на общей шкале от 0 до 100%."""
    raw = str(pct_text).strip().replace("%", "").replace(",", ".")
    try:
        value = max(0.0, min(100.0, float(raw)))
    except ValueError:
        return '<span class="driver-share-value">—</span>'
    return (
        '<span class="driver-share">'
        '<span class="driver-share-track" aria-hidden="true">'
        f'<span style="width:{value:g}%"></span></span>'
        f'<span class="driver-share-value">{_esc(pct_text)}</span>'
        "</span>"
    )


def _build_problems_html(texts_dict: OrderedDict) -> str:
    """Обнаруженные проблемы: сворачивание на уровне вопроса и каждой проблемы."""
    question_items: List[Tuple[int, Any, Dict[str, Any]]] = []
    for qnum, data in texts_dict.items():
        if isinstance(data, dict):
            try:
                sort_key = int(qnum)
            except (TypeError, ValueError):
                sort_key = 9999
            question_items.append((sort_key, qnum, data))
    question_items.sort(key=lambda x: x[0])

    blocks: List[str] = []
    for _, qnum, data in question_items:
        problems = _parse_problems(data.get("analysis_text"))
        if not problems:
            continue
        qtext = _question_text(qnum, data)
        problem_items: List[str] = []
        for prob in problems:
            quotes = list(prob.get("bullets") or [])
            quote_html = "".join(
                f'<blockquote class="client-quote"><p>{_esc(q)}</p></blockquote>' for q in quotes
            )
            desc = (prob.get("description") or "").strip()
            desc_html = f'<p class="problem-desc">{_esc(desc)}</p>' if desc else ""
            freq = prob.get("freq")
            share_html = f'<span class="comment-count">{freq:.0f}%</span>' if freq is not None else ""
            examples_html = (
                f'<span class="problem-examples">{len(quotes)} примеров</span>' if quotes else ""
            )
            quotes_block = quote_html or '<p class="muted">Примеры комментариев не указаны.</p>'
            problem_items.append(
                f'<details class="comment-details problem-details">'
                f'<summary class="comment-summary">'
                f'<span class="comment-toggle-icon" aria-hidden="true">▶</span>'
                f'<span class="comment-question">{_esc(prob["title"])}</span>'
                f"{share_html}{examples_html}"
                f"</summary>"
                f'<div class="comment-body">'
                f"{desc_html}"
                f'<div class="problem-quotes">{quotes_block}</div>'
                f"</div></details>"
            )
        blocks.append(
            f'<details class="comment-details problems-question-group" id="problems-q{qnum}">'
            f'<summary class="comment-summary">'
            f'<span class="comment-toggle-icon" aria-hidden="true">▶</span>'
            f'<span class="comment-question">'
            f'<span class="q-num">№{qnum}.</span> {_esc(qtext)}'
            f"</span>"
            f'<span class="comment-count">{len(problems)} проблем</span>'
            f"</summary>"
            f'<div class="comment-body problems-question-body">'
            f"{''.join(problem_items)}"
            f"</div></details>"
        )

    if not blocks:
        return '<p class="muted">Проблемы не выявлены или недостаточно комментариев для анализа.</p>'
    return "".join(blocks)


def _build_insights(problems: List[Dict[str, Any]], max_insights: int = 5) -> List[Dict[str, str]]:
    """Топ-N инсайтов из анализа комментариев выбранного вопроса."""
    insights: List[Dict[str, str]] = []
    tones = ["danger", "warning", "warning", "warning", "warning"]
    for i, p in enumerate(problems[:max_insights]):
        freq_txt = f"{p['freq']:.0f}%" if p.get("freq") is not None else "Часть"
        if i == 0:
            text = f"{freq_txt} негативных комментариев связаны с темой «{_esc(p['title'])}»."
        else:
            text = f"{freq_txt} клиентов отмечают проблему «{_esc(p['title'])}»."
        insights.append(
            {
                "tone": tones[i] if i < len(tones) else "warning",
                "text": text,
            }
        )
    if not insights:
        insights.append(
            {
                "tone": "warning",
                "text": "Недостаточно данных анализа комментариев для блока инсайтов.",
            }
        )
    return insights[:max_insights]


def _svg_line_chart(series: List[Dict[str, Any]], width: int = 520, height: int = 220) -> str:
    if not series:
        return '<div class="chart-empty">Нет данных для графика</div>'
    n = len(series)
    pad_l, pad_r, pad_t, pad_b = 40, 28, 18, 44
    w = width - pad_l - pad_r
    h = height - pad_t - pad_b
    y_base = pad_t + h
    plot_right = width - pad_r
    axis_stroke = "#3d4d63"
    axes = (
        f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{y_base}" '
        f'stroke="{axis_stroke}" stroke-width="1.5"/>'
        f'<line x1="{pad_l}" y1="{y_base}" x2="{plot_right}" y2="{y_base}" '
        f'stroke="{axis_stroke}" stroke-width="1.5"/>'
    )

    def _chart_y(score: float) -> float:
        if score >= 5:
            return float(pad_t)
        if score <= 3:
            return float(y_base)
        # 4 ближе к нижней границе (3), чем к середине шкалы 3–5
        if score <= 4:
            t = (score - 3.0) / 1.0
            return y_base - t * h * 0.32
        t = (score - 4.0) / 1.0
        return (y_base - h * 0.32) - t * h * 0.68

    coords = []
    for i, point in enumerate(series):
        x = pad_l + (w * i / max(n - 1, 1))
        y = _chart_y(point["score"])
        coords.append((x, y, point))
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in coords)
    area = poly + f" {coords[-1][0]:.1f},{y_base:.1f} {coords[0][0]:.1f},{y_base:.1f}"
    grad_id = f"csi-area-{abs(id(series)) % 1000000}"
    area_fill = (
        f'<defs><linearGradient id="{grad_id}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="#4FCA65" stop-opacity="0.55"/>'
        f'<stop offset="55%" stop-color="#4FCA65" stop-opacity="0.28"/>'
        f'<stop offset="100%" stop-color="#4FCA65" stop-opacity="0.05"/>'
        f"</linearGradient></defs>"
        f'<polygon points="{area}" fill="url(#{grad_id})" stroke="none"/>'
    )
    grid_lines = []
    for val in (3, 4, 5):
        y = _chart_y(float(val))
        color = "#ff4d5a55" if val == 3 else "#4FCA6555" if val == 4 else "#ffffff22"
        grid_lines.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{plot_right}" y2="{y:.1f}" '
            f'stroke="{color}" stroke-dasharray="4 4"/>'
            f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" fill="#6f7d90" font-size="11">{val}</text>'
        )
    points = "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="#4FCA65" stroke="#0b0e14" stroke-width="2"/>'
        f'<text x="{x:.1f}" y="{y - 10:.1f}" text-anchor="middle" fill="#e8ecf1" font-size="11">{p["score"]:.2f}</text>'
        for x, y, p in coords
    )
    label_step = 1
    if n > 12:
        label_step = 3
    elif n > 8:
        label_step = 2
    label_parts = []
    for i, (x, _, p) in enumerate(coords):
        if i % label_step != 0 and i != n - 1:
            continue
        month_txt = _esc(p.get("axis") or p.get("short") or p["label"])
        label_parts.append(
            f'<text x="{x:.1f}" y="{y_base + 16:.1f}" text-anchor="middle" fill="#8b95a5" font-size="11">{month_txt}</text>'
        )
    return (
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'class="line-chart" xmlns="http://www.w3.org/2000/svg" '
        f'font-family="Montserrat, sans-serif">'
        f"{area_fill}"
        f"{axes}"
        f"{''.join(grid_lines)}"
        f'<polyline fill="none" stroke="#4FCA65" stroke-width="2.5" points="{poly}"/>'
        f"{points}{''.join(label_parts)}</svg>"
    )


def _rating_monthly_chart_html(
    per_question_csi_scores: Optional[Dict[str, str]],
    current_score: Optional[float] = None,
    width: int = 520,
    height: int = 170,
) -> str:
    """График средней оценки по месяцам (как в блоке «Динамика CSI»)."""
    series = _parse_csi_series(per_question_csi_scores)
    if not series:
        return ""
    score = current_score if current_score is not None else series[-1]["score"]
    score_text = f"{score:.2f}" if score is not None else "—"
    mom_html = _csi_mom_delta_html(series)
    return (
        f'<div class="rating-q-monthly">'
        f'<div class="rating-q-monthly-label">Динамика по месяцам</div>'
        f'<div class="chart-wrap chart-wrap-compact">'
        f"{_svg_line_chart(series, width=width, height=height)}"
        f'<div class="chart-side">'
        f'<div class="big">{score_text}</div>'
        f'<div class="label">Средняя оценка</div>'
        f"{mom_html}"
        f"</div></div></div>"
    )


def _svg_bar_chart(rows: List[Dict[str, Any]], width: int = 520, height: int = 210) -> str:
    """Столбцы одним градиентом: зелёный динамики CSI сверху, красный на оценке 1."""
    if not rows:
        return '<div class="chart-empty">Нет данных для распределения</div>'
    pad_l, pad_r, pad_t, pad_b = 92, 108, 6, 6
    plot_w = max(width - pad_l - pad_r, 1)
    n = len(rows)
    row_h = (height - pad_t - pad_b) / max(n, 1)
    bar_h = min(18, row_h * 0.52)
    max_pct = max((float(r["pct"]) for r in rows), default=0) or 1
    grad_id = f"csi-bar-{abs(id(rows)) % 1000000}"
    y_top = pad_t + (row_h - bar_h) / 2
    y_bot = y_top + (n - 1) * row_h + bar_h
    if y_bot <= y_top:
        y_bot = y_top + 1
    parts = [
        (
            f'<defs><linearGradient id="{grad_id}" gradientUnits="userSpaceOnUse" '
            f'x1="0" y1="{y_top:.1f}" x2="0" y2="{y_bot:.1f}">'
            f'<stop offset="0%" stop-color="#4FCA65"/>'
            f'<stop offset="22%" stop-color="#4FCA65"/>'
            f'<stop offset="48%" stop-color="#E2B84A"/>'
            f'<stop offset="74%" stop-color="#F06A3C"/>'
            f'<stop offset="100%" stop-color="#FF4D5A"/>'
            f"</linearGradient></defs>"
        ),
    ]
    for i, row in enumerate(rows):
        cy = pad_t + (i + 0.5) * row_h
        bar_y = cy - bar_h / 2
        bar_w = (float(row["pct"]) / max_pct) * plot_w
        if float(row["pct"]) > 0:
            bar_w = max(bar_w, bar_h)
        stars = "★" * int(row["star"])
        fill = ""
        if bar_w > 0:
            fill = (
                f'<rect x="{pad_l}" y="{bar_y:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" '
                f'rx="{bar_h / 2:.1f}" fill="url(#{grad_id})"/>'
            )
        parts.append(
            f'<text x="8" y="{cy:.1f}" text-anchor="start" dominant-baseline="middle" '
            f'fill="url(#{grad_id})" font-size="12">{int(row["star"])} {stars}</text>'
            f'<rect x="{pad_l}" y="{bar_y:.1f}" width="{plot_w:.1f}" height="{bar_h:.1f}" '
            f'rx="{bar_h / 2:.1f}" fill="#ffffff" fill-opacity="0.05"/>'
            f"{fill}"
            f'<text x="{width - 10:.1f}" y="{cy:.1f}" text-anchor="end" dominant-baseline="middle" '
            f'fill="#e8ecf1" font-size="12">{row["count"]} ({float(row["pct"]):.1f}%)</text>'
        )
    return (
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'class="bar-chart" xmlns="http://www.w3.org/2000/svg" '
        f'preserveAspectRatio="xMinYMid meet" '
        f'font-family="Montserrat, sans-serif">'
        f"{''.join(parts)}</svg>"
    )


def _question_text(qnum: Any, data: Dict[str, Any]) -> str:
    return data.get("question_text") or f"Вопрос №{qnum}"


def _normalize_choice_distribution(dist: Any) -> List[Tuple[str, float]]:
    if dist is None:
        return []
    if isinstance(dist, (list, tuple)):
        items = list(dist)
    elif hasattr(dist, "items"):
        items = list(dist.items())
    else:
        try:
            items = list(dist)
        except TypeError:
            return []
    rows: List[Tuple[str, float]] = []
    for pair in items:
        try:
            answer, pct = pair
            rows.append((str(answer), float(pct)))
        except (TypeError, ValueError):
            continue
    rows.sort(key=lambda x: x[1], reverse=True)
    return rows


def _choice_histogram_html(distribution: List[Tuple[str, float]]) -> str:
    if not distribution:
        return '<div class="chart-empty">Нет данных для распределения</div>'
    rows_html = []
    for label, pct in distribution:
        width = max(min(pct, 100.0), 0.0)
        rows_html.append(
            f'<div class="choice-bar-row">'
            f'<div class="choice-bar-label" title="{_esc(label)}">{_esc(label)}</div>'
            f'<div class="choice-bar-track">'
            f'<div class="choice-bar-fill" style="width:{width:.1f}%;'
            f'background:#4FCA65"></div>'
            f"</div>"
            f'<div class="choice-bar-value">{pct:.1f}%</div>'
            f"</div>"
        )
    return f'<div class="choice-histogram">{"".join(rows_html)}</div>'


def _is_additional_question(qnum: Any) -> bool:
    try:
        return int(qnum) != 1
    except (TypeError, ValueError):
        return True


def _is_comment_placeholder_answer(answer: Any) -> bool:
    """Заглушки и метки открытого ответа — не варианты для гистограммы."""
    s = str(answer).strip().lower()
    if not s:
        return True
    if re.search(r"^ваш\s+комментар", s, re.I):
        return True
    open_markers = (
        "прокомментируйте",
        "комментируйте",
        "оставьте комментар",
        "укажите в комментар",
        "свободный ответ",
        "свободный ввод",
        "введите текст",
    )
    return any(m in s for m in open_markers)


def _meaningful_choice_distribution(dist: Any) -> List[Tuple[str, float]]:
    """Распределение ответов без заглушки «Ваш комментарий», доли пересчитаны на 100%."""
    normalized = _normalize_choice_distribution(dist)
    filtered = [(a, p) for a, p in normalized if not _is_comment_placeholder_answer(a)]
    if not filtered:
        return []
    total = sum(p for _, p in filtered)
    if total <= 0:
        return filtered
    return [(a, p / total * 100.0) for a, p in filtered]


def _is_non_rating_csi_score(value: Any) -> bool:
    return str(value or "").strip().lower() == "не рейтинговый опрос"


def _question_stats_total_responses(data: Dict[str, Any]) -> int:
    try:
        total = int(data.get("total_responses") or 0)
    except (TypeError, ValueError):
        total = 0
    if total > 0:
        return total
    counts = dict(data.get("rating_score_counts") or {})
    if counts:
        return sum(int(v) for v in counts.values())
    return 0


def _build_question_stat_block(qnum: Any, data: Dict[str, Any]) -> str:
    qtext = _question_text(qnum, data)
    qtype = data.get("question_type")

    if qtype == "rating":
        counts = dict(data.get("rating_score_counts") or {})
        total = sum(int(v) for v in counts.values())
        if total <= 0:
            return ""
        avg = _avg_from_counts(counts)
        avg_text = f"{avg:.2f}" if avg is not None else "—"
        distribution = _rating_distribution(counts)
        chart = _svg_bar_chart(distribution, width=560, height=180)
        monthly_chart = _rating_monthly_chart_html(
            data.get("per_question_csi_scores"),
            current_score=avg,
            width=520,
            height=170,
        )
        return (
            f'<article class="rating-q-block">'
            f'<h4 class="rating-q-title"><span class="q-num">№{qnum}.</span> {_esc(qtext)}</h4>'
            f'<div class="rating-q-meta">Средняя оценка: <strong>{avg_text} / 5</strong> · '
            f"ответов: <strong>{total}</strong></div>"
            f"{monthly_chart}"
            f'<div class="rating-q-distribution">{chart}</div>'
            f"</article>"
        )

    if data.get("suppress_choice_distribution"):
        return ""
    distribution = _meaningful_choice_distribution(data.get("choice_distribution"))
    if not distribution:
        return ""
    total = _question_stats_total_responses(data)
    total_html = f" · ответов: <strong>{total}</strong>" if total else ""
    chart = _choice_histogram_html(distribution)
    return (
        f'<article class="rating-q-block choice-q-block">'
        f'<h4 class="rating-q-title"><span class="q-num">№{qnum}.</span> {_esc(qtext)}</h4>'
        f'<div class="rating-q-meta">Распределение ответов{total_html}</div>'
        f"{chart}"
        f"</article>"
    )


def _build_additional_questions_stats(
    texts_dict: OrderedDict,
    include_first_question: bool = False,
) -> str:
    """Статистика по вопросам: rating/choice распределения."""
    if not texts_dict:
        return '<p class="muted">Нет данных по вопросам.</p>'

    question_items: List[Tuple[int, Any, Dict[str, Any]]] = []
    for qnum, data in texts_dict.items():
        if isinstance(data, dict):
            try:
                sort_key = int(qnum)
            except (TypeError, ValueError):
                sort_key = 9999
            question_items.append((sort_key, qnum, data))
    question_items.sort(key=lambda x: x[0])

    blocks: List[str] = []
    for _, qnum, data in question_items:
        if not include_first_question and not _is_additional_question(qnum):
            continue
        block = _build_question_stat_block(qnum, data)
        if block:
            blocks.append(block)

    if blocks:
        return f'<div class="rating-questions-grid">{"".join(blocks)}</div>'
    return '<p class="muted">Нет вопросов с оценками или вариантами ответов за выбранный период.</p>'


def _appendix_html(texts_dict: OrderedDict) -> str:
    blocks = []
    for qnum, data in texts_dict.items():
        if not isinstance(data, dict):
            continue
        comments = data.get("comments")
        if not comments:
            continue
        qtext = data.get("question_text") or f"Вопрос №{qnum}"
        rows = []
        for item in sorted(comments, key=lambda row: str(row.get("answer_date") or "")):
            date = _esc(item.get("answer_date") or "")
            comment = _esc(str(item["comment"]).strip())
            rows.append(f"<tr><td>{date}</td><td>{comment}</td></tr>")
        comment_count = len(rows)
        blocks.append(
            f'<section class="appendix-block" id="appendix-q{qnum}">'
            f'<details class="comment-details">'
            f'<summary class="comment-summary">'
            f'<span class="comment-toggle-icon" aria-hidden="true">▶</span>'
            f'<span class="comment-question">{_esc(qtext)}</span>'
            f'<span class="comment-count">{comment_count} коммент.</span>'
            f"</summary>"
            f'<div class="comment-body">'
            f'<table class="appendix-table"><thead><tr><th>Дата</th><th>Комментарий</th></tr></thead>'
            f"<tbody>{''.join(rows)}</tbody></table>"
            f"</div>"
            f"</details></section>"
        )
    if not blocks:
        return '<p class="muted">Комментарии для приложения отсутствуют.</p>'
    return "".join(blocks)


def _format_trigger_label(trigger_id: Any, trigger_name: Optional[str]) -> str:
    """Строка триггера для шапки отчёта, например «3106 - общий опрос BRO»."""
    tid = str(trigger_id).strip() if trigger_id is not None else ""
    tname = str(trigger_name).strip() if trigger_name else ""
    if tid and tname:
        return f"{tid} - {tname}"
    if tid:
        return tid
    if tname:
        return tname
    return "—"


def _report_subtitle(trigger_name: Optional[str]) -> str:
    """Подзаголовок отчёта с названием продукта из триггера."""
    product = str(trigger_name).strip() if trigger_name else ""
    if product:
        return f"Расширенный отчет с анализом оценок и клиентских комментариев по продукту {product}"
    return "Расширенный отчет с анализом оценок и клиентских комментариев"


def _report_subtitle_html(trigger_name: Optional[str]) -> str:
    """Подзаголовок в две строки для HTML."""
    product = str(trigger_name).strip() if trigger_name else ""
    line1 = "Расширенный отчет с анализом оценок и клиентских комментариев"
    if product:
        return f"{_esc(line1)}<br>{_esc(f'по продукту {product}')}"
    return _esc(line1)


def _render_csi_metrics(
    score: str,
    rating: Optional[int],
    rating_count: int,
    rating_pct: float,
    responses: int,
    comments: int,
    driver: str,
    trigger: str,
) -> str:
    """Единый блок показателей для экрана и HTML-отчётов."""

    def count(value: int) -> str:
        return f"{value:,}".replace(",", "\u202f")

    def metric(kind: str, label: str, path: str, value_html: str) -> str:
        return (
            f'<div class="csi-metric csi-metric--{kind}">'
            f'<dt><svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">'
            f'<path d="{path}"/></svg>{label}</dt>'
            f"<dd>{value_html}</dd></div>"
        )

    rating_value = f"{rating} ★ <span>{count(rating_count)} ({rating_pct:.1f}%)</span>" if rating else "—"
    items = [
        metric("score", "CSI Score", "M3 3v18h18M7 15l4-5 4 3 6-7", f"{_esc(score)} <span>/ 5</span>"),
        metric(
            "rating",
            "Самая частая оценка",
            "M12 2l3.1 6.4 7 1-5.1 5 1.2 7-6.2-3.3-6.2 3.3 1.2-7-5.1-5 7-1Z",
            rating_value,
        ),
        metric("responses", "Ответы", "M9 5H5v16h14V5h-4M9 3h6v4H9zM8 14l3 3 5-6", count(responses)),
        metric(
            "comments",
            "Комментарии",
            "M21 12a9 9 0 0 1-13 8l-5 1 1-5a9 9 0 1 1 17-4ZM8 10h8M8 14h5",
            count(comments),
        ),
        metric(
            "driver",
            "Главный драйвер негатива",
            "M10.3 4a2 2 0 0 1 3.4 0l8 14a2 2 0 0 1-1.7 3H4a2 2 0 0 1-1.7-3ZM12 10v4m0 3v.1",
            _esc(driver),
        ),
        metric(
            "trigger", "Триггер", "M3 3h9l10 10-9 9L3 12ZM9 8a1 1 0 1 1-2 0 1 1 0 0 1 2 0", _esc(trigger)
        ),
    ]
    return (
        '<section class="csi-metrics" aria-label="Ключевые показатели CSI">'
        "<dl>" + "".join(items) + "</dl></section>"
    )


def _report_cover_image_path() -> str:
    """Файл обложки отчёта (не карточка лендинга CSI_2.0)."""
    img_dir = os.path.join(ROOT, "static", "img")
    path = os.path.join(img_dir, "Обложкаа.png")
    return path if os.path.isfile(path) else ""


def _cover_image_src() -> str:
    """Возвращает data URI обложки для автономного HTML-файла."""
    cover_path = _report_cover_image_path()
    if not cover_path:
        return ""
    with open(cover_path, "rb") as f:
        encoded = base64.b64encode(f.read()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _platform_cover_image_url() -> str:
    """URL обложки для превью на платформе (без multi‑MB base64 в API)."""
    cover_path = _report_cover_image_path()
    if not cover_path:
        return ""
    from urllib.parse import quote

    return f"/static/img/{quote(os.path.basename(cover_path))}"


def _platform_report_cover_css(
    scope_selector: str = "#csi-platform-report-root",
    cover_src: str = "",
) -> str:
    """Фон шапки отчёта. На платформе — URL; в скачиваемом HTML — data URI."""
    if not cover_src:
        cover_src = _platform_cover_image_url()
    if not cover_src:
        return ""
    return f"""
{scope_selector} .page {{
  padding-top: 0;
}}
{scope_selector} .csi-report-hero-shell {{
  position: relative;
  margin-left: -22px;
  margin-right: -22px;
  margin-top: 0;
  width: calc(100% + 44px);
  padding: 0 22px 8px;
  box-sizing: border-box;
  min-height: 300px;
  overflow: visible;
}}
{scope_selector} .csi-report-hero-shell::before {{
  content: '';
  position: absolute;
  left: 50%;
  right: auto;
  top: 0;
  width: 100vw;
  max-width: none;
  height: 360px;
  transform: translateX(-50%);
  background-image: url("{cover_src}");
  background-size: cover;
  background-position: center top;
  background-repeat: no-repeat;
  z-index: 0;
  pointer-events: none;
}}
{scope_selector} .csi-report-hero-shell::after {{
  content: '';
  position: absolute;
  left: 50%;
  right: auto;
  top: 0;
  width: 100vw;
  max-width: none;
  height: 360px;
  transform: translateX(-50%);
  background: linear-gradient(
    180deg,
    rgba(13, 17, 23, 0.05) 0%,
    rgba(13, 17, 23, 0.45) 50%,
    #0D1117 92%
  );
  z-index: 1;
  pointer-events: none;
}}
{scope_selector} .csi-report-hero-shell .hero-branding,
{scope_selector} .csi-report-hero-shell .csi-report-meta-panes {{
  position: relative;
  z-index: 2;
}}
"""


def _render_page_cover_html(embed_cover: bool = True) -> str:
    """Обложка в base64 для скачиваемого HTML; на платформе — через _platform_report_cover_css."""
    if not embed_cover:
        return ""
    cover_src = _cover_image_src()
    if not cover_src:
        return ""
    return f'<div class="page-cover" style="background-image: url(\'{cover_src}\')"></div>'


def _build_month_report_parts(
    texts_dict,
    csi_scores=None,
    dynamics_csi_scores=None,
    trigger_id=None,
    trigger_name=None,
    period_label=None,
    time_option="all",
    report_question_routing=None,
    is_non_rating_survey: Optional[bool] = None,
    pane_suffix: str = "",
):
    """Собирает HTML-блоки отчёта за один месяц."""

    suffix = f"-{pane_suffix}" if pane_suffix else ""

    if report_question_routing:
        insights_q = report_question_routing.get("insights_question")
        improvement_q = report_question_routing.get("improvement_question")
    else:
        _, first_data = _get_first_question_key_and_data(texts_dict)
        last_qnum, _ = _get_last_question_key_and_data(texts_dict)
        insights_q = 1 if first_data else None
        improvement_q = last_qnum

    month_series = _parse_csi_series(csi_scores or {})
    dynamics_series = _parse_csi_series(dynamics_csi_scores or csi_scores or {})
    _, q1_data = _first_rating_question(texts_dict)
    rating_counts = dict((q1_data or {}).get("rating_score_counts") or {})
    avg_score = _avg_from_counts(rating_counts)
    if avg_score is None and month_series:
        avg_score = month_series[-1]["score"]
    total_responses = sum(int(v) for v in rating_counts.values())
    if not total_responses and month_series:
        total_responses = month_series[-1]["count"]
    if not total_responses and month_series:
        total_responses = sum(p["count"] for p in month_series)

    total_comments = 0
    for data in texts_dict.values():
        if isinstance(data, dict):
            total_comments += int(data.get("comments_total_count") or 0)

    mode_star, mode_cnt, mode_pct = _mode_rating(rating_counts)
    insights_problems = _problems_from_question(texts_dict, insights_q)
    if not insights_problems:
        insights_problems = _problems_from_any_available_question(texts_dict)
    improvement_problems = _problems_from_question(texts_dict, improvement_q)
    if not improvement_problems:
        improvement_problems = _problems_from_any_available_question(
            texts_dict,
            prefer_improvement=True,
        )
    drivers = _build_drivers(improvement_problems)
    insights = _build_insights(insights_problems, max_insights=5)
    distribution = _rating_distribution(rating_counts)
    if is_non_rating_survey is None:
        is_non_rating_survey = not _is_rating_survey(texts_dict)
    additional_questions_html = _build_additional_questions_stats(
        texts_dict,
        include_first_question=is_non_rating_survey,
    )
    problems_html = _build_problems_html(texts_dict)
    main_driver = insights_problems[0]["title"] if insights_problems else "Недостаточно данных"

    effective_period_label = period_label or build_period_label(csi_scores, time_option)
    product_title = trigger_name or "CSI опрос"
    trigger_label = _format_trigger_label(trigger_id, trigger_name)
    trigger_kpi_label = str(trigger_name).strip() if trigger_name else "—"
    report_subtitle = _report_subtitle(trigger_name)
    report_subtitle_html = _report_subtitle_html(trigger_name)
    report_date = datetime.now().strftime("%d.%m.%y")
    current_score = _score_from_series_for_month(month_series, effective_period_label, avg_score)
    if current_score is None:
        current_score = avg_score
    dynamics_current_score = _score_from_series_for_month(
        dynamics_series,
        effective_period_label,
        current_score,
    )

    insight_cards = "".join(
        f'<div class="insight insight-{item["tone"]}">'
        f'<span class="insight-icon"></span><p>{item["text"]}</p></div>'
        for item in insights
    )

    driver_rows = "".join(
        f'<tr><td><span class="driver-name">{_esc(d["name"])}</span></td>'
        f'<td class="driver-share-cell">{_driver_share_chart(d["pct"])}</td></tr>'
        for d in drivers
    )

    current_score_text = f"{current_score:.2f}" if current_score is not None else "—"
    avg_score_text = f"{avg_score:.2f}" if avg_score is not None else "—"
    distribution_chart = _svg_bar_chart(distribution, width=520, height=168)
    dynamics_line_chart = _svg_line_chart(dynamics_series, width=520, height=300)
    dynamics_mom_html = _csi_mom_delta_html_for_month(dynamics_series, effective_period_label)
    dynamics_current_score_text = (
        f"{dynamics_current_score:.2f}" if dynamics_current_score is not None else "—"
    )

    insights_block_html = (
        f'<div class="card card-insights">'
        f'<h3 class="section-title">Топ-5 инсайтов</h3>'
        f"{insight_cards}"
        f"</div>"
    )
    drivers_content_html = (
        (
            f"<table>"
            f"<thead><tr><th>Драйвер</th><th>Доля</th></tr></thead>"
            f"<tbody>{driver_rows}</tbody>"
            f"</table>"
        )
        if driver_rows
        else '<div class="chart-empty">Нет данных о долях драйверов</div>'
    )
    drivers_block_html = (
        f'<div class="card" id="appendix-drivers{suffix}">'
        f'<h3 class="section-title">Драйверы улучшения</h3>'
        f"{drivers_content_html}"
        f"</div>"
    )

    is_rating_survey = not is_non_rating_survey
    analytics_layout_class = "analytics-layout"
    if is_rating_survey:
        distribution_block_html = (
            f'<div class="csi-distribution-block" id="appendix-distribution{suffix}">'
            f'<h3 class="section-title">Распределение оценок</h3>'
            f'<div class="csi-distribution-avg">Средняя оценка: {avg_score_text} / 5</div>'
            f"{distribution_chart}"
            f"</div>"
        )
        analytics_left_html = f'<div class="analytics-left">{insights_block_html}{drivers_block_html}</div>'
        analytics_right_html = (
            f'<div class="card card-dynamics">'
            f'<h3 class="section-title csi-dynamics-title">Динамика CSI</h3>'
            f'<div class="csi-dynamics-body">'
            f'<div class="csi-dynamics-chart-area">'
            f'<span class="csi-axis-y">Оценка</span>'
            f'<div class="csi-dynamics-plot">{dynamics_line_chart}</div>'
            f'<span class="csi-axis-x">Месяц</span>'
            f"</div>"
            f'<div class="csi-dynamics-kpi">'
            f'<div class="big">{dynamics_current_score_text}</div>'
            f'<div class="label">CSI Score</div>'
            f"{dynamics_mom_html}"
            f"</div>"
            f"</div>"
            f"{distribution_block_html}"
            f"</div>"
        )
    else:
        analytics_left_html = insights_block_html
        analytics_right_html = drivers_block_html

    hero_class = "hero hero-non-rating" if is_non_rating_survey else "hero"

    if is_non_rating_survey:
        meta_box_class = "meta-box meta-box-grid"
        meta_box_inner_html = (
            f'<div class="meta-cell meta-row-period"><span>Период опроса</span>'
            f"<strong>{_esc(effective_period_label)}</strong></div>"
            f'<div class="meta-cell meta-row-trigger"><span>Триггер</span>'
            f"<strong>{_esc(trigger_label)}</strong></div>"
            f'<div class="meta-cell meta-row-comments"><span>Кол-во комментариев</span>'
            f"<strong>{total_comments}</strong></div>"
            f'<div class="meta-cell meta-row-driver"><span>Главный драйвер негатива</span>'
            f'<strong class="driver-red">{_esc(main_driver)}</strong></div>'
        )
        kpi_section_html = ""
    else:
        meta_box_class = "meta-box"
        meta_box_inner_html = ""
        kpi_section_html = _render_csi_metrics(
            current_score_text,
            mode_star,
            mode_cnt,
            mode_pct,
            total_responses,
            total_comments,
            main_driver,
            trigger_kpi_label,
        )

    return {
        "texts_dict": texts_dict,
        "hero_class": hero_class,
        "meta_box_class": meta_box_class,
        "meta_box_inner_html": meta_box_inner_html,
        "kpi_section_html": kpi_section_html,
        "analytics_layout_class": analytics_layout_class,
        "analytics_left_html": analytics_left_html,
        "analytics_right_html": analytics_right_html,
        "additional_questions_html": additional_questions_html,
        "problems_html": problems_html,
        "period_label": effective_period_label,
        "product_title": product_title,
        "trigger_id": trigger_id,
        "report_subtitle": report_subtitle,
        "report_subtitle_html": report_subtitle_html,
        "report_date": report_date,
        "suffix": suffix,
    }


def _render_month_meta_html(parts: Dict[str, Any]) -> str:
    inner = parts.get("meta_box_inner_html") or ""
    if not str(inner).strip():
        return ""
    return f'<div class="{parts["meta_box_class"]}">{inner}</div>'


def _render_month_main_html(parts: Dict[str, Any]) -> str:
    """Основное содержимое месяца без шапки."""
    suffix = parts.get("suffix") or ""
    return (
        f"{parts['kpi_section_html']}"
        f'<section class="{parts["analytics_layout_class"]}">'
        f"{parts['analytics_left_html']}"
        f"{parts['analytics_right_html']}"
        f"</section>"
        f'<section class="card" id="additional-questions{suffix}">'
        f'<h3 class="section-title">Статистика по вопросам</h3>'
        f"{parts['additional_questions_html']}"
        f"</section>"
        f'<section class="card" id="appendix-problems{suffix}">'
        f'<h3 class="section-title">Обнаруженные проблемы</h3>'
        f"{parts['problems_html']}"
        f"</section>"
        f'<section class="card" id="appendix-comments{suffix}">'
        f'<h3 class="section-title">Приложение: комментарии клиентов</h3>'
        f"{_appendix_html(parts['texts_dict'])}"
        f"</section>"
        f'<footer class="footer">'
        f"<span>CSI REPORT | {_esc(parts['period_label'])}</span>"
        f"<span>{_esc(parts['trigger_id'] or '—')} — {_esc(parts['product_title'])} | {parts['report_date']}</span>"
        f"</footer>"
    )


def _render_month_body_html(parts: Dict[str, Any]) -> str:
    """HTML содержимого одного месяца (hero, KPI, аналитика, приложения)."""
    header_html = (
        f'<header class="{parts["hero_class"]}">'
        f'<div class="hero-branding">'
        f'<h1 class="report-main-title">CSI-отчет</h1>'
        f'<p class="report-subtitle">{parts["report_subtitle_html"]}</p>'
        f"</div>"
        f"{_render_month_meta_html(parts)}"
        f"</header>"
    )
    return header_html + _render_month_main_html(parts)


@lru_cache(maxsize=12)
def _asset(name):
    return (ROOT / "static" / name).read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def _export_fonts():
    """Встраивает локальный шрифт, чтобы скачанный отчёт открывался без сети."""
    css = _asset("css/fonts.css")
    for path in re.findall(r"url\(/static/(fonts/[\w.-]+\.woff2)\)", css):
        data = (ROOT / "static" / path).read_bytes()
        css = css.replace("/static/" + path, "data:font/woff2;base64," + base64.b64encode(data).decode())
    return css


def _report_styles():
    return _asset("css/csi-base.css").replace("/* METRICS */", _asset("css/csi-metrics.css"))


def _csi_period_tab_styles() -> str:
    return _asset("css/csi-tabs.css").strip()


def _csi_standalone_export_extras() -> str:
    """Стили вкладок и шапки, которые в превью живут в csi.html, а не в CSS отчёта."""
    return _asset("css/csi-export.css")


def _csi_standalone_export_script() -> str:
    return _asset("js/csi-export.js")


def _csi_period_tab_script() -> str:
    return _asset("js/csi-tabs.js")


def create_multi_month_html_report(
    month_reports: List[Dict[str, Any]],
    embed_cover: bool = True,
) -> BytesIO:
    """Создаёт HTML-отчёт с вкладками по месяцам (каждая вкладка — один месяц)."""
    if not month_reports:
        raise ValueError("month_reports не может быть пустым")

    def _tab_sort_key(item: Dict[str, Any]) -> Tuple[int, int]:
        label = str(item.get("month_label") or item.get("period_label") or "")
        if item.get("time_option") == "all" or _is_span_period_label(label):
            return (10000, 0)
        return _month_sort_key(label)

    sorted_reports = sorted(month_reports, key=_tab_sort_key)

    page_cover_html = _render_page_cover_html(embed_cover)

    def _tab_label(item: Dict[str, Any], idx: int) -> str:
        label = str(item.get("month_label") or item.get("period_label") or "")
        if item.get("time_option") == "all" or _is_span_period_label(label):
            return "Весь год"
        return label or f"Месяц {idx + 1}"

    month_labels = [_tab_label(item, idx) for idx, item in enumerate(sorted_reports)]
    month_only = [label for label in month_labels if label != "Весь год"]
    if len(month_only) > 1:
        period_range = f"{month_only[0]} — {month_only[-1]}"
    elif month_only:
        period_range = month_only[0]
    else:
        period_range = month_labels[0]
    active_idx = len(sorted_reports) - 1

    tabs_html = "".join(
        f'<button type="button" class="csi-report-period-tab{" is-active" if idx == active_idx else ""}" '
        f'data-tab-idx="{idx}" role="tab" aria-selected="{"true" if idx == active_idx else "false"}">'
        f'<span class="csi-report-period-tab-icon" aria-hidden="true">{"★" if label == "Весь год" else "📅"}</span>'
        f'<span class="csi-report-period-tab-label">{_esc(label)}</span>'
        f"</button>"
        for idx, label in enumerate(month_labels)
    )

    meta_panes_html = []
    content_panes_html = []
    for idx, item in enumerate(sorted_reports):
        parts = _build_month_report_parts(
            item.get("texts_dict"),
            csi_scores=item.get("csi_scores"),
            dynamics_csi_scores=item.get("dynamics_csi_scores"),
            trigger_id=item.get("trigger_id"),
            trigger_name=item.get("trigger_name"),
            period_label=item.get("period_label") or item.get("month_label"),
            time_option=item.get("time_option", "month"),
            report_question_routing=item.get("report_question_routing"),
            is_non_rating_survey=item.get("is_non_rating_survey"),
            pane_suffix=str(idx),
        )
        if idx == 0:
            subtitle_html = parts["report_subtitle_html"]
        active_class = " is-active" if idx == active_idx else ""
        meta_panes_html.append(
            f'<div class="csi-report-meta-pane{active_class}" data-tab-idx="{idx}">'
            f"{_render_month_meta_html(parts)}"
            f"</div>"
        )
        content_panes_html.append(
            f'<div class="csi-report-tab-pane{active_class}" data-tab-idx="{idx}" role="tabpanel">'
            f"{_render_month_main_html(parts)}"
            f"</div>"
        )

    html_doc = f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CSI отчёт — {_esc(period_range)}</title>
<style>
{_export_fonts()}
{_report_styles()}
{_csi_period_tab_styles()}
</style>
</head>
<body>
<div class="page">
  {page_cover_html}
  <div class="csi-report-hero-shell">
    <div class="hero-branding">
      <h1 class="report-main-title">CSI-отчет</h1>
      <p class="report-subtitle">{subtitle_html}</p>
    </div>
    <div class="csi-report-meta-panes">
      {"".join(meta_panes_html)}
    </div>
    <div class="csi-report-tabs-wrap">
      <div class="csi-report-period-tabs" role="tablist" aria-label="Периоды отчёта">
        {tabs_html}
      </div>
    </div>
  </div>
  {"".join(content_panes_html)}
</div>
<script>{_csi_period_tab_script()}</script>
</body>
</html>"""

    return BytesIO(html_doc.encode("utf-8"))


def create_html_report(
    texts_dict,
    csi_scores=None,
    dynamics_csi_scores=None,
    trigger_id=None,
    trigger_name=None,
    period_label=None,
    time_option="all",
    report_question_routing=None,
    is_non_rating_survey: Optional[bool] = None,
    embed_cover: bool = True,
):
    """Создаёт HTML-отчёт и возвращает BytesIO."""
    parts = _build_month_report_parts(
        texts_dict,
        csi_scores=csi_scores,
        dynamics_csi_scores=dynamics_csi_scores,
        trigger_id=trigger_id,
        trigger_name=trigger_name,
        period_label=period_label,
        time_option=time_option,
        report_question_routing=report_question_routing,
        is_non_rating_survey=is_non_rating_survey,
    )
    page_cover_html = _render_page_cover_html(embed_cover)
    period_label = parts["period_label"]
    month_body_html = _render_month_body_html(parts)

    html_doc = f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CSI отчёт — {_esc(period_label)}</title>
<style>
{_export_fonts()}
{_report_styles()}
</style>
</head>
<body>
<div class="page">
  {page_cover_html}
  {month_body_html}
    </div>
</body>
</html>"""

    return BytesIO(html_doc.encode("utf-8"))


def _strip_at_media_block(css: str, media_header: str) -> str:
    start = css.find(media_header)
    if start < 0:
        return css
    brace = css.find("{", start)
    if brace < 0:
        return css
    depth = 0
    for idx in range(brace, len(css)):
        char = css[idx]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return css[:start] + css[idx + 1 :]
    return css


def _remove_css_rule_at_line_start(css: str, selector: str) -> str:
    """Удаляет блок правила только если селектор с начала строки (не :not(.page-cover) и т.п.)."""
    pos = 0
    while True:
        idx = css.find(selector, pos)
        if idx < 0:
            return css
        if idx != 0 and css[idx - 1] != "\n":
            pos = idx + 1
            continue
        brace = idx + len(selector)
        while brace < len(css) and css[brace] in " \t\r":
            brace += 1
        if brace >= len(css) or css[brace] != "{":
            pos = idx + 1
            continue
        depth = 0
        end = brace
        for j in range(brace, len(css)):
            if css[j] == "{":
                depth += 1
            elif css[j] == "}":
                depth -= 1
                if depth == 0:
                    end = j
                    break
        else:
            return css
        css = css[:idx] + css[end + 1 :]
        pos = idx


def extract_report_styles_for_platform(
    scope_selector: str = "#csi-platform-report-root",
    cover_src: str = "",
) -> str:
    """Полный CSS отчёта для модалки и автономного HTML (ширина задаётся контейнером)."""
    styles = _report_styles()
    tab_styles = _csi_period_tab_styles()
    while "@media (max-width: 1100px)" in tab_styles:
        tab_styles = _strip_at_media_block(tab_styles, "@media (max-width: 1100px)")
    if tab_styles and tab_styles not in styles:
        styles = styles + "\n" + tab_styles
    styles = _remove_css_rule_at_line_start(styles, ".page-cover::after")
    styles = _remove_css_rule_at_line_start(styles, ".page-cover")
    while "@media (max-width: 1100px)" in styles:
        styles = _strip_at_media_block(styles, "@media (max-width: 1100px)")
    styles = styles.replace(":root {", f"{scope_selector} {{", 1)
    if "body {" in styles:
        styles = styles.replace("body {", f"{scope_selector} {{", 1)
    styles = styles.replace("\n* {", f"\n{scope_selector} * {{", 1)
    styles = styles.replace("\nsvg text {", f"\n{scope_selector} svg text {{", 1)
    styles = styles.replace(
        ".page > :not(.page-cover) {",
        f"{scope_selector} .page > * {{",
        1,
    )
    platform_shell = _asset("css/csi-platform.css").replace("#csi-platform-report-root", scope_selector)

    return (
        styles
        + platform_shell
        + _platform_report_cover_css(
            scope_selector,
            cover_src=cover_src or "",
        )
    )
