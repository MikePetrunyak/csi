import json
import tempfile
import unittest
from pathlib import Path

from inquiries.weekly import compare_weeks


class WeeklyComparisonTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def candidate(self, start, token, total):
        path = self.root / (start + ".json")
        path.write_text(
            json.dumps(
                {
                    "период_выгрузки": {"дата_начала": start},
                    "отчет_для_команд": {
                        "Category": {
                            "total": total,
                            "percent": 12,
                            "subcategories": [
                                {
                                    "name": "Sub",
                                    "count": total,
                                    "deep_analysis": {"examples": ["private customer text"]},
                                }
                            ],
                        }
                    },
                }
            )
        )
        return (0, token, path.name, str(path))

    def comparison(self):
        candidates = [
            self.candidate("2026-10-19", "19.10-25.10", 50),
            self.candidate("2026-10-26", "26.10-01.11", 100),
            self.candidate("2026-11-02", "02.11-08.11", 150),
            self.candidate("2026-11-09", "09.11-15.11", 200),
            self.candidate("2026-11-16", "16.11-22.11", 300),
            self.candidate("2026-11-23", "23.11-29.11", 400),
            self.candidate("2026-11-30", "30.11-06.12", 999),
        ]
        selected = ["19.10-25.10", "09.11-15.11", "23.11-29.11", "30.11-06.12"]
        return compare_weeks(candidates, "Category", "23.11-29.11", selected, "broker", "", lambda p, t: p)

    def test_only_selected_periods_in_chronological_order(self):
        result = self.comparison()
        self.assertEqual(
            [row["label"] for row in result["periods"]],
            ["19.10-25.10", "09.11-15.11", "23.11-29.11", "30.11-06.12"],
        )
        self.assertEqual(result["computed"]["other_selected_periods_average"], (50 + 200 + 999) / 3)
        self.assertNotIn("private customer text", json.dumps(result))

    def test_missing_period_is_not_zero(self):
        candidates = [self.candidate("2026-11-23", "23.11-29.11", 300)]
        result = compare_weeks(
            candidates,
            "Category",
            "23.11-29.11",
            ["16.11-22.11", "23.11-29.11"],
            "broker",
            "",
            lambda p, t: p,
        )
        self.assertIsNone(result["computed"]["other_selected_periods_average"])
        self.assertEqual(result["unavailable_weeks"], ["16.11-22.11"])
        self.assertIsNone(result["computed"]["active_vs_average_percent"])

    def test_zero_average_has_no_percentage_change(self):
        candidates = [
            self.candidate("2026-11-16", "16.11-22.11", 0),
            self.candidate("2026-11-23", "23.11-29.11", 25),
        ]
        result = compare_weeks(
            candidates,
            "Category",
            "23.11-29.11",
            ["16.11-22.11", "23.11-29.11"],
            "broker",
            "",
            lambda p, t: p,
        )
        self.assertEqual(result["computed"]["other_selected_periods_average"], 0)
        self.assertIsNone(result["computed"]["active_vs_average_percent"])
