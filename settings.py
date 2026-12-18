"""Пути к исходным данным и локальным результатам сервиса."""

import os
import re
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


def configured_path(name, default):
    path = Path(os.getenv(name) or default).expanduser()
    return (ROOT / path).resolve()


# Внутри платформы можно использовать уже загруженные базы только для чтения.
default_data = ROOT / "data"
if not default_data.exists() and any(
    (ROOT.parent / folder).is_dir() for folder in ("База CSI", "База Обращения")
):
    default_data = ROOT.parent
DATA_DIR = configured_path("ANALYSIS_DATA_DIR", default_data)
OUTPUT_DIR = ROOT / "outputs"
CSI_FOLDERS = {"broker": "BRO", "iin": "ИиН", "pfm": "PFM", "si": "СИ"}
MONTHS = (
    "Январь",
    "Февраль",
    "Март",
    "Апрель",
    "Май",
    "Июнь",
    "Июль",
    "Август",
    "Сентябрь",
    "Октябрь",
    "Ноябрь",
    "Декабрь",
)


def csi_directory(tribe):
    if tribe not in CSI_FOLDERS:
        raise ValueError("Неизвестный дивизион CSI")
    folder = DATA_DIR / "База CSI" / CSI_FOLDERS[tribe]
    return configured_path("CSI_JSON_REPORTS_DIR", folder) if tribe == "broker" else folder


def yyyy_mm_to_period_label(token):
    match = re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])", token)
    if match:
        return f"{MONTHS[int(match[2]) - 1]} {match[1]}"
    return None
