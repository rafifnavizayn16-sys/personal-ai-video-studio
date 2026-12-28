import unittest
from datetime import datetime, timezone
from work_schedule import is_production_window


class WorkScheduleTests(unittest.TestCase):
    def test_evening_window_starts_at_1900_wib(self):
        self.assertFalse(is_production_window(datetime.fromisoformat("2026-12-29T18:59:00+07:00")))
        self.assertTrue(is_production_window(datetime.fromisoformat("2026-12-29T19:00:00+07:00")))

    def test_morning_window_ends_at_1000_wib(self):
        self.assertTrue(is_production_window(datetime.fromisoformat("2026-12-30T09:59:59+07:00")))
        self.assertFalse(is_production_window(datetime.fromisoformat("2026-12-30T10:00:00+07:00")))

    def test_utc_timestamp_is_converted_to_wib(self):
        self.assertTrue(is_production_window(datetime(2026, 12, 29, 12, 30, tzinfo=timezone.utc)))
        self.assertFalse(is_production_window(datetime(2026, 12, 29, 4, 0, tzinfo=timezone.utc)))


if __name__ == "__main__":
    unittest.main()
