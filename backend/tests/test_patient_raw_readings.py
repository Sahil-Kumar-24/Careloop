"""Regression coverage for retaining the last valid PPG estimate per metric."""

import unittest
from unittest.mock import patch

from backend.app import main


class FakeCursor:
    def __init__(self, readings, estimates):
        self.readings = readings
        self.estimates = estimates
        self.statements = []
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, params=None):
        self.statements.append((query, params))
        self.rows = self.estimates if "WITH metric_estimates AS" in query else self.readings

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def cursor(self):
        return self.fake_cursor


class PatientRawReadingsTests(unittest.TestCase):
    def test_patient_response_keeps_latest_valid_metrics_beyond_recent_window(self):
        """Mocked rows are test fixtures, not evidence of real sensor measurements."""
        latest_raw_window = {
            "raw_reading_id": 900,
            "device_id": "CL-ESP32-DEMO-01",
            "ppg_quality_status": "No_Contact",
            "experimental_pulse_bpm": None,
            "experimental_spo2_percent": None,
        }
        latest_valid_estimates = [
            {
                "raw_reading_id": 700,
                "device_id": "CL-ESP32-DEMO-01",
                "measured_at_utc": "2026-11-24T11:18:02",
                "received_at_utc": "2026-11-24T11:18:04",
                "estimate_metric": "pulse",
                "estimate_value": 75,
                "ppg_quality_status": "Estimate_Available",
            },
            {
                "raw_reading_id": 700,
                "device_id": "CL-ESP32-DEMO-01",
                "measured_at_utc": "2026-11-24T11:18:02",
                "received_at_utc": "2026-11-24T11:18:04",
                "estimate_metric": "spo2",
                "estimate_value": 100,
                "ppg_quality_status": "Estimate_Available",
            },
        ]
        cursor = FakeCursor([latest_raw_window], latest_valid_estimates)

        with patch("backend.app.main.get_conn", return_value=FakeConnection(cursor)):
            response = main.get_my_raw_sensor_readings(
                limit=120,
                user={"role": "Patient", "patient_id": 6},
            )

        self.assertEqual(response["patient_id"], 6)
        self.assertEqual(response["readings"], [latest_raw_window])
        self.assertEqual(response["latest_valid_estimates"], latest_valid_estimates)
        estimate_query, params = cursor.statements[1]
        self.assertIn("JOIN devices d ON d.device_id = r.device_id AND d.patient_id = r.patient_id", estimate_query)
        self.assertEqual(params, (6, 6))


if __name__ == "__main__":
    unittest.main()
