from datetime import date, timedelta
import importlib.util
from pathlib import Path
import unittest


SPEC = importlib.util.spec_from_file_location(
    "sync_due", Path(__file__).resolve().parents[1] / "scripts" / "sync_due.py"
)
schedule = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(schedule)


class ScheduleTests(unittest.TestCase):
    def test_first_four_days(self):
        self.assertEqual([
            schedule.sync_due("schedule", schedule.ANCHOR + timedelta(days=i))
            for i in range(5)
        ], [True, False, False, False, True])

    def test_exact_interval_across_months_years_and_leap_day(self):
        start = date(2027, 1, 1)
        days = [start + timedelta(days=i) for i in range(800)]
        due = [day for day in days if schedule.sync_due("schedule", day)]
        self.assertTrue(all((b - a).days == 4 for a, b in zip(due, due[1:])))
        self.assertGreater(len(due), 190)

    def test_manual_and_push_bypass_gate(self):
        off_day = schedule.ANCHOR + timedelta(days=1)
        for event in ("workflow_dispatch", "push"):
            with self.subTest(event=event):
                self.assertTrue(schedule.sync_due(event, off_day))
