"""API отчётов и фонового запуска с локальными входными данными."""

import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import app
from settings import OUTPUT_DIR


class AnalysisApiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.client = app.test_client()
        folder = self.root / "База CSI" / "BRO"
        folder.mkdir(parents=True)
        for label in ("Март 2026", "Апрель 2026"):
            data = {
                "period": label,
                "triggers": [
                    {
                        "trigger_id": 659,
                        "trigger_name": "Пополнение БС",
                        "csi_scores": {label: "4.50 (Количество оценок: 2)"},
                        "first_question": {
                            "type": "rating",
                            "question_text": "Оценка",
                            "rating_score_counts": {"4": 1, "5": 1},
                        },
                    }
                ],
            }
            (folder / f"CSI_report_{label.replace(' ', '_')}.json").write_text(
                json.dumps(data), encoding="utf-8"
            )
        env = patch.dict(
            os.environ,
            {
                "ANALYSIS_DATA_DIR": str(self.root),
                "CSI_JSON_REPORTS_DIR": str(folder),
            },
        )
        env.start()
        self.addCleanup(env.stop)
        self.args = {"event_type": 659, "period_type": "2026-04,2026-03"}
        self.job = {
            "scriptPath": "csi_json_report.py",
            "args": ["--event_type", 659, "--period_type", "2026-03"],
        }

    def test_page_includes_two_dialogs_and_local_assets(self):
        page = self.client.get("/").get_data(as_text=True)
        for path in ("/csi", "/csi.html"):
            self.assertEqual(self.client.get(path).get_data(as_text=True), page)
        self.assertEqual(page.count('role="dialog"'), 2)
        for kind in ("csi", "obr"):
            self.assertIn(f'id="{kind}-card"', page)
            self.assertIn(f'aria-controls="{kind}-modal"', page)
            self.assertIn(f'id="{kind}-modal"', page)
            self.assertIn(f'id="{kind}-form"', page)
        assets = set(re.findall(r'(?:src|href)="(/static/[^"]+)"', page))
        self.assertIn("/static/js/dialogs.js", assets)
        self.assertIn("/static/js/csi.js", assets)
        self.assertIn("/static/js/inquiries.js", assets)
        for asset in sorted(assets):
            with self.client.get(asset) as response:
                self.assertEqual(response.status_code, 200, asset)
                if asset.endswith(".css"):
                    css = response.get_data(as_text=True)
                    for url in re.findall(r"""url\(['"]?(/static/[^'")]+)""", css):
                        with self.client.get(url) as resource:
                            self.assertEqual(resource.status_code, 200, url)

    def test_trigger_calendar_tracks_available_json(self):
        url = "/api/csi-broker-report/catalog"
        triggers = self.client.get(url).json["triggers"]
        self.assertEqual(
            triggers, [{"id": 659, "name": "Пополнение БС", "periods": ["2026-03", "2026-04"]}]
        )
        folder = self.root / "База CSI" / "BRO"
        (folder / "CSI_report_Март_2026.json").write_text('{"triggers":[]}', encoding="utf-8")
        self.assertEqual(self.client.get(url).json["triggers"][0]["periods"], ["2026-04"])
        self.assertEqual(self.client.get(url + "?tribe=unknown").status_code, 400)

    def test_annual_file_without_months_is_selectable(self):
        folder = self.root / "База CSI" / "BRO"
        annual = {"period": "2026", "triggers": [{"trigger_id": 13, "trigger_name": "Сводка"}]}
        (folder / "CSI_report_2026_BRO.json").write_text(json.dumps(annual), encoding="utf-8")
        triggers = self.client.get("/api/csi-broker-report/catalog").json["triggers"]
        self.assertEqual(triggers[0]["periods"], ["2026-all"])
        result = self.client.get("/api/csi-broker-report-view?event_type=13&period_type=2026-all")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["view"]["months"][0]["period"], "Весь год")

    def test_csi_data_view_and_download(self):
        base = "/api/csi-broker-report"
        for mode in ("-json", "-view"):
            result = self.client.get(base + mode, query_string=self.args)
            self.assertEqual(result.status_code, 200)
            payload = result.json["view" if mode == "-view" else "data"]
            self.assertEqual([m["period"] for m in payload["months"]], ["Март 2026", "Апрель 2026"])
        for mode in ("", "-download"):
            result = self.client.get(base + mode, query_string=self.args)
            self.assertEqual(result.status_code, 200)
            self.assertIn("Пополнение БС", result.get_data(as_text=True))
            self.assertNotIn(b"PLACEHOLDER", result.data)
            self.assertIn(b".line-chart", result.data)
            if mode:
                self.assertIn(b"data:image/png;base64", result.data)
                self.assertIn(b"data:font/woff2;base64", result.data)
                self.assertIn("attachment", result.headers["Content-Disposition"])

    def test_csi_validation_and_missing_data(self):
        for args, status in [
            ({}, 400),
            (dict(self.args, tribe="other"), 400),
            (dict(self.args, event_type=1000), 404),
            (dict(self.args, period_type="2025-01"), 404),
        ]:
            response = self.client.get("/api/csi-broker-report-json", query_string=args)
            self.assertEqual(response.status_code, status)
            self.assertFalse(response.json["success"])

    def test_background_result_and_reconnect(self):
        result = self.client.post("/api/execute-script-with-progress", json=self.job)
        self.assertEqual(result.status_code, 200)
        url = "/api/inquiries-progress/" + result.json["task_id"]
        stream = self.client.get(url).get_data(as_text=True)
        events = [json.loads(line[6:]) for line in stream.splitlines() if line.startswith("data: ")]
        last = events[-1]
        self.assertTrue(last.get("completed"), last)
        filename = last["file_path"]
        self.addCleanup((OUTPUT_DIR / filename).unlink, missing_ok=True)
        self.assertEqual(last["progress"], 100)
        self.assertIn(last["file_path"], self.client.get(url).get_data(as_text=True))
        for route, key in [("view-csi-report", "name"), ("download-inquiries-report", "path")]:
            with self.client.get("/api/" + route, query_string={key: filename}) as response:
                self.assertEqual(response.status_code, 200)
                self.assertIn(b"<!DOCTYPE html>", response.data)

    def test_comments_render_directly_from_json(self):
        path = self.root / "База CSI" / "BRO" / "CSI_report_Март_2026.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["triggers"][0]["comments"] = [
            {"question_text": "Оценка", "answer_date": "2026-03-20", "comment": "Поздний <пример>"},
            {"question_text": "Оценка", "answer_date": "2026-03-02", "comment": "Первый отзыв"},
            {"question_text": "Оценка", "answer_date": "2026-03-02", "comment": "Второй отзыв"},
            {"question_text": "Оценка", "answer_date": "2026-03-09", "comment": "   "},
            {"question_text": "Оценка", "answer_date": "2026-03-10", "comment": None},
        ]
        path.write_text(json.dumps(report), encoding="utf-8")
        response = self.client.get("/api/csi-broker-report-view", query_string=self.args)
        self.assertEqual(response.status_code, 200)
        html = response.json["view"]["months"][0]["body_html"]
        self.assertIn("3 коммент.", html)
        self.assertLess(html.index("Первый отзыв"), html.index("Второй отзыв"))
        self.assertLess(html.index("Второй отзыв"), html.index("Поздний &lt;пример&gt;"))

    def test_only_json_report_jobs_are_accepted(self):
        for endpoint in ("execute-script", "execute-script-with-progress"):
            with patch("jobs.execute") as execute:
                result = self.client.post("/api/" + endpoint, json=dict(self.job, scriptPath="other.py"))
                self.assertEqual(result.status_code, 400)
                self.assertFalse(result.json["success"])
                execute.assert_not_called()
        result = self.client.get("/api/download-inquiries-report", query_string={"path": "other.bin"})
        self.assertEqual(result.status_code, 400)

    def test_invalid_jobs_and_paths(self):
        for data in [
            {"scriptPath": "app.py", "args": []},
            dict(self.job, args=["--event_type"]),
            dict(self.job, args=self.job["args"] + ["--json_dir", "/"]),
            dict(self.job, scriptPath="unknown.py"),
        ]:
            self.assertEqual(
                self.client.post("/api/execute-script-with-progress", json=data).status_code, 400
            )
        for name in ("../app.py", "../example.html", "requirements.txt", ".env"):
            result = self.client.get("/api/download-inquiries-report", query_string={"path": name})
            self.assertEqual(result.status_code, 400)

    def test_comparison_uses_only_selected_weeks(self):
        folder = self.root / "База Обращения" / "BRO"
        folder.mkdir(parents=True)
        for name, count in [("02.03-08.03", 12), ("09.03-15.03", 15), ("16.03-22.03", 300)]:
            payload = {"отчет_для_команд": {"Полис": {"total": count}}}
            (folder / (name + ".json")).write_text(json.dumps(payload), encoding="utf-8")
        with patch("inquiries.routes.DATA_DIR", self.root):
            catalog = self.client.get("/api/broker-week-reports").json
            self.assertEqual(catalog["themes"], ["Полис"])
            self.assertEqual(catalog["weeks"][0]["week_key"], "2026-03-02")
            self.assertEqual(catalog["weeks"][-1]["end_date"], "2026-03-22")
            result = self.client.get(
                "/api/inquiries-weekly-comparison",
                query_string={
                    "week": "09.03-15.03",
                    "theme": "Полис",
                    "period": ["02.03-08.03", "09.03-15.03"],
                },
            )
        self.assertEqual(result.status_code, 200)
        data = result.json
        self.assertTrue(data["success"])
        self.assertEqual([row["total"] for row in data["periods"]], [12, 15])
        self.assertEqual(data["computed"]["other_selected_periods_average"], 12)
        self.assertEqual(data["computed"]["active_vs_average_percent"], 25)

    def test_comparison_requires_active_week_in_periods(self):
        result = self.client.get(
            "/api/inquiries-weekly-comparison",
            query_string={"theme": "Полис", "week": "09.03-15.03", "period": "02.03-08.03"},
        )
        self.assertEqual(result.status_code, 400)

    def test_worker_failure_is_not_reported_as_success(self):
        missing = dict(self.job, args=["--event_type", 659, "--period_type", "2025-01"])
        response = self.client.post("/api/execute-script", json=missing)
        self.assertEqual(response.status_code, 500)
        self.assertFalse(response.json["success"])
        self.assertIn("Нет JSON", response.json["error"])
        self.assertNotIn("file_path", response.json)

    def test_year_view_and_download_include_aggregate_and_months(self):
        folder = self.root / "База CSI" / "BRO"
        report = json.loads((folder / "CSI_report_Март_2026.json").read_text(encoding="utf-8"))
        report["period"] = "Март 2026 — Апрель 2026"
        report["periods"] = ["Март 2026", "Апрель 2026"]
        (folder / "CSI_report_2026_BRO.json").write_text(json.dumps(report), encoding="utf-8")
        query = {"event_type": 659, "period_type": "2026-all"}
        base = "/api/csi-broker-report"
        response = self.client.get(base + "-view", query_string=query)
        self.assertEqual(response.status_code, 200)
        view = response.json["view"]
        self.assertEqual([m["period"] for m in view["months"]], ["Март 2026", "Апрель 2026", "Весь год"])
        self.assertEqual(view["active_tab_idx"], 2)
        for suffix in ("", "-download"):
            response = self.client.get(base + suffix, query_string=query)
            self.assertEqual(response.status_code, 200)
            self.assertIn("Весь год", response.get_data(as_text=True))

    def test_month_catalog_updates_after_file_replacement(self):
        url = "/api/csi-broker-report-json"
        self.assertEqual(self.client.get(url, query_string=self.args).status_code, 200)
        path = self.root / "База CSI" / "BRO" / "CSI_report_Март_2026.json"
        path.write_text(json.dumps({"period": "Март 2026", "triggers": []}), encoding="utf-8")
        self.assertEqual(self.client.get(url, query_string=self.args).status_code, 404)
        year = self.client.get(url, query_string={"event_type": 659, "period_type": "2026-all"})
        self.assertEqual([row["period"] for row in year.json["data"]["months"]], ["Апрель 2026"])
