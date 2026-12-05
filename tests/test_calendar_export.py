"""Regression tests for the offline .ics export."""

from __future__ import annotations

import unittest

from calendar_export import build_compatible_ics, build_plan_ics


def sample_plan() -> dict:
    return {
        "plan_id": "testplan",
        "title": "大连两日教学样例",
        "status": "confirmed",
        "request": {"start_date": "2026-12-05", "end_date": "2026-12-06"},
        "days": [
            {
                "day_index": 1,
                "date": "2026-12-05",
                "theme": "海边",
                "items": [
                    {
                        "type": "transit",
                        "purpose": "arrival",
                        "from_name": "大连北站",
                        "to_name": "星海广场舒适型酒店（样例）",
                        "mode": "public",
                        "start": "09:30",
                        "end": "10:50",
                        "minutes": 80,
                        "fare": {"amount": 11.62},
                    },
                    {
                        "type": "attraction",
                        "poi_id": "xinghai_square",
                        "name": "星海广场",
                        "start": "11:10",
                        "end": "12:30",
                        "ticket": {"amount": 0},
                        "opening": {"open": "00:00", "close": "24:00"},
                    },
                ],
            },
            {
                "day_index": 2,
                "date": "2026-12-06",
                "theme": "返程",
                "items": [
                    {
                        "type": "transit",
                        "purpose": "departure",
                        "from_name": "星海广场",
                        "to_name": "大连北站",
                        "mode": "public",
                        "start": "15:00",
                        "end": "16:20",
                        "minutes": 80,
                        "fare": {"amount": 11.62},
                    }
                ],
            },
        ],
    }


class CalendarExportTests(unittest.TestCase):
    def test_full_itinerary_and_stable_uids(self) -> None:
        ics = build_plan_ics(sample_plan())
        self.assertIn("BEGIN:VCALENDAR", ics)
        self.assertIn("住宿 · 星海广场舒适型酒店（样例）", ics)
        self.assertIn("到达 · 大连北站", ics)
        self.assertIn("返程 · 星海广场", ics)
        self.assertEqual(ics.count("BEGIN:VEVENT"), 4)
        self.assertIn("UID:testplan-2026-12-05-attraction-xinghai_square@xingji.local", ics)
        self.assertIn("DTSTART;VALUE=DATE:20261205", ics)
        self.assertIn("DTEND;VALUE=DATE:20261207", ics)

    def test_all_lines_folded_and_crlf(self) -> None:
        raw = build_plan_ics(sample_plan()).encode("utf-8")
        self.assertIn(b"\r\n", raw)
        self.assertEqual(raw.count(b"\r\n"), raw.count(b"\n"))
        lines = raw.decode("utf-8").split("\r\n")
        self.assertTrue(all(len(line.encode("utf-8")) <= 75 for line in lines))

    def test_compatibility_mode_has_only_attractions(self) -> None:
        ics = build_compatible_ics(sample_plan())
        self.assertEqual(ics.count("BEGIN:VEVENT"), 1)
        for prop in ("METHOD:", "CATEGORIES:", "TRANSP:", "VALUE=DATE"):
            self.assertNotIn(prop, ics)
        self.assertIn("LOCATION:星海广场", ics)

    def test_options_can_omit_transit_and_hotel(self) -> None:
        ics = build_plan_ics(sample_plan(), include_transit=False, include_hotel=False)
        self.assertEqual(ics.count("BEGIN:VEVENT"), 1)
        self.assertNotIn("住宿 ·", ics)
        self.assertNotIn("到达 ·", ics)


if __name__ == "__main__":
    unittest.main()
