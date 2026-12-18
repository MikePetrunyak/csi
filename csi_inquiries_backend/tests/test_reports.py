"""Проверки разделения недельных отчётов по дивизионам."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import app


class InquiriesWeekReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.payload = {
            "период_выгрузки": {"дата_начала": None, "дата_окончания": None},
            "отчет_для_команд": {"Погашение паев": {"total": 519}, "Другое": {"total": 13}},
        }
        for folder, filename, data in [
            ("База Обращения/УКП", "28.09-04.10_результаты_v8.23.json", self.payload),
            (
                "База Обращения/СФН",
                "28.09-04.10_результаты_СФН-v0.3.6.json",
                {
                    "период_выгрузки": {"дата_начала": None, "дата_окончания": None},
                    "отчет_для_команд": {"Налогообложение и льготы": {"total": 126}},
                },
            ),
            ("База Обращения/BRO", "28.09 по 04.10_2026.json", {"division": "broker"}),
            ("Обращения", "05.10-11.10.json", {"division": "legacy"}),
        ]:
            target = self.root / folder / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(data))
        self.client = app.test_client()
        folder = patch("inquiries.routes.DATA_DIR", self.root)
        folder.start()
        self.addCleanup(folder.stop)

    def test_ukp_catalog_reads_themes_and_normalizes_cross_month_week(self):
        response = self.client.get("/api/broker-week-reports?tribe=ukp")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["themes"], ["Погашение паев", "Другое"])
        self.assertEqual(len(data["weeks"]), 1)
        self.assertEqual(data["weeks"][0]["week_key"], "2026-09-28")
        self.assertEqual(data["weeks"][0]["end_date"], "2026-10-04")

    def test_same_week_does_not_mix_broker_and_ukp(self):
        ukp = self.client.get("/api/broker-week-report?tribe=ukp&week=28.09-04.10").get_json()
        broker = self.client.get("/api/broker-week-report?week=28.09-04.10").get_json()
        self.assertEqual(ukp["data"]["отчет_для_команд"]["Погашение паев"]["total"], 519)
        self.assertEqual(ukp["data"]["период_выгрузки"]["дата_начала"], "2026-09-28")
        self.assertEqual(broker["data"]["division"], "broker")
        self.assertEqual(self.payload["период_выгрузки"]["дата_начала"], None)

    def test_sfn_catalog_and_report_are_separate_from_ukp_and_broker(self):
        response = self.client.get("/api/broker-week-reports?tribe=sfn")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["themes"], ["Налогообложение и льготы"])
        self.assertEqual(data["weeks"][0]["week_key"], "2026-09-28")
        self.assertEqual(data["weeks"][0]["end_date"], "2026-10-04")
        response = self.client.get("/api/broker-week-report?tribe=sfn&week=28.09-04.10")
        self.assertEqual(response.status_code, 200)
        categories = response.get_json()["data"]["отчет_для_команд"]
        self.assertEqual(categories, {"Налогообложение и льготы": {"total": 126}})
        self.assertEqual(
            self.client.get("/api/broker-week-report?tribe=sfn&week=05.10-11.10").status_code, 404
        )

    def test_missing_ukp_week_does_not_fall_back_to_broker_or_legacy(self):
        self.assertEqual(
            self.client.get("/api/broker-week-report?tribe=ukp&week=05.10-11.10").status_code, 404
        )
        self.assertEqual(self.client.get("/api/broker-week-report?week=05.10-11.10").status_code, 200)

    def test_unknown_division_and_invalid_week_are_rejected(self):
        for url in [
            "/api/broker-week-reports?tribe=../BRO",
            "/api/broker-week-report?tribe=sbszh&week=28.09-04.10",
            "/api/broker-week-report?tribe=ukp&week=../28.09-04.10",
        ]:
            self.assertEqual(self.client.get(url).status_code, 400)

    def test_sbszh_zero_operations_are_excluded_from_catalog_and_report(self):
        from inquiries.factories import normalize_sbszh_factory_report, sbszh_factory_catalog

        payload = {
            "отчет_для_команд": {
                "НСЖ": {
                    "Корректная классификация": {
                        "subcategories": [
                            {"operation": "100% возврат взносов", "name": "Возврат", "count": 0},
                            {"operation": "Восстановление", "name": "Восстановление", "count": 0},
                            {"operation": "Дожитие", "name": "Выплата", "count": 3},
                        ]
                    }
                }
            },
            "фабрики_операции": {
                "НСЖ": [
                    {"операция": "100% возврат взносов", "количество": 0},
                    {"операция": "Восстановление", "количество": 0},
                    {"операция": "Дожитие", "количество": 3},
                ]
            },
        }
        self.assertEqual(sbszh_factory_catalog(payload)[0]["operations"], ["Дожитие"])
        report = normalize_sbszh_factory_report(payload, "НСЖ")
        self.assertEqual(list(report["отчет_для_команд"]), ["Дожитие"])
        self.assertEqual(len(report["обращения_по_категориям"]["строки"]), 1)
