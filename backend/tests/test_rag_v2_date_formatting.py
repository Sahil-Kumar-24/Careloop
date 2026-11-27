from contextlib import contextmanager
from datetime import datetime
import unittest
from unittest.mock import patch

from backend.app.agents import rag_v2_service


class _FakeCursor:
    def __init__(self, appointment_date):
        self.appointment_date = appointment_date
        self.query = ""

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def execute(self, query, params=None):
        self.query = query

    def fetchone(self):
        if "FROM appointments" in self.query:
            return {"appointment_date": self.appointment_date}
        return None


class _FakeConnection:
    def __init__(self, appointment_date):
        self.appointment_date = appointment_date

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def cursor(self):
        return _FakeCursor(self.appointment_date)


class RelativeDateFormattingTests(unittest.TestCase):
    def test_days_are_formatted_without_leading_zero_on_any_platform(self):
        cases = (
            (
                datetime(2026, 2, 3),
                datetime(2026, 2, 10, 9, 30),
                ("Tuesday, 3 Feb 2026", "Wednesday, 4 Feb 2026", "Friday, 6 Feb 2026", "Tuesday, 10 Feb 2026"),
            ),
            (
                datetime(2026, 2, 14),
                datetime(2026, 2, 28, 9, 30),
                ("Saturday, 14 Feb 2026", "Sunday, 15 Feb 2026", "Tuesday, 17 Feb 2026", "Saturday, 28 Feb 2026"),
            ),
        )

        with patch.object(rag_v2_service, "AGENTS_V2_RELATIVE_DATES", True):
            for base_date, appointment_date, expected_dates in cases:
                @contextmanager
                def fake_get_conn():
                    yield _FakeConnection(appointment_date)

                with self.subTest(base_date=base_date), patch.object(rag_v2_service, "get_conn", fake_get_conn):
                    result = rag_v2_service.resolve_relative_dates(
                        "today; tomorrow; in 3 days; next appointment",
                        patient_id=123,
                        base_date=base_date,
                    )

                    for expected_date in expected_dates:
                        self.assertIn(expected_date, result)
                    self.assertIn("at 09:30 AM", result)
