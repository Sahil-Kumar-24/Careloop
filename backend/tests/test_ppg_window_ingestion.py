"""Unit coverage for prototype PPG windows; all database access is mocked."""

import json
import math
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

from backend.app import main


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class FakeCursor:
    def __init__(self, duplicate=False):
        self.duplicate = duplicate
        self.statements = []
        self.lastrowid = 901
        self._one = None
        self._all = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, query, params=None):
        self.statements.append((query, params))
        self._one = None
        self._all = []
        if self.duplicate and query.lstrip().startswith("INSERT INTO raw_sensor_readings"):
            import pymysql

            raise pymysql.err.IntegrityError(1062, "duplicate synthetic test key")
        if "SELECT device_type FROM devices" in query:
            self._one = {"device_type": "ESP32_Watch"}
        if query.lstrip().startswith("INSERT INTO sensor_readings"):
            self.lastrowid += 1

    def fetchone(self):
        return self._one

    def fetchall(self):
        return self._all


class FakeConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def cursor(self):
        return self.fake_cursor


def make_window(*, ir_baseline=120_000, accel_x_peak=20, pulse=72, spo2=97, end_ms=None):
    """Build deterministic synthetic input for unit tests only."""
    if end_ms is None:
        end_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    samples = []
    for index in range(100):
        phase = (2 * math.pi * index) / 25
        samples.append(
            main.PpgSampleIn(
                ir_count=max(0, int(ir_baseline + 2_000 * math.sin(phase))),
                red_count=max(0, int(90_000 + 1_200 * math.sin(phase))),
                accel_x_raw=accel_x_peak if index % 2 else -accel_x_peak,
                accel_y_raw=15,
                accel_z_raw=16_380,
            )
        )
    return main.PpgWindowIn(
        device_id="SYNTHETIC-PPG-UNIT-01",
        window_start_ms=end_ms - 3_960,
        measured_at_ms=end_ms,
        sample_rate_hz=25,
        algorithm_id="MAXREFDES117_MAXIM_25HZ_100",
        samples=samples,
        experimental_pulse_bpm=pulse,
        experimental_spo2_percent=spo2,
    )


class PpgWindowIngestionTests(unittest.TestCase):
    def test_device_window_route_is_registered_as_post(self):
        route = next(route for route in main.app.routes if getattr(route, "path", None) == "/device/ppg-windows")
        self.assertIn("POST", route.methods)
        self.assertIs(route.endpoint, main.ingest_ppg_window)

    def _call_with_fake_db(self, reading, *, duplicate=False):
        cursor = FakeCursor(duplicate=duplicate)
        with patch.object(main, "get_conn", return_value=FakeConnection(cursor)), patch.object(
            main, "_authenticate_device", return_value=52
        ) as authenticate:
            result = main.ingest_ppg_window(reading, "synthetic-device-key")
        authenticate.assert_called_once_with(cursor, reading.device_id, "synthetic-device-key")
        return result, cursor

    def test_valid_window_persists_compact_real_sample_preview_and_heartbeat(self):
        result, cursor = self._call_with_fake_db(make_window())

        self.assertEqual(result["status"], "stored")
        self.assertEqual(result["raw_reading_id"], 901)
        self.assertEqual(result["data_kind"], "raw_ppg_with_experimental_estimates_not_medical_measurements")
        self.assertEqual(result["ppg_quality_status"], "Estimate_Available")
        insert = cursor.statements[0]
        heartbeat = next(statement for statement in cursor.statements if "UPDATE devices SET last_seen_at" in statement[0])
        self.assertIn("INSERT INTO raw_sensor_readings", insert[0])
        self.assertIn("ppg_waveform_json", insert[0])
        self.assertEqual(insert[1][0:2], (52, "SYNTHETIC-PPG-UNIT-01"))
        self.assertEqual(insert[1][9:11], (25, 100))
        sensor_inserts = [statement for statement in cursor.statements if statement[0].lstrip().startswith("INSERT INTO sensor_readings")]
        self.assertEqual(len(sensor_inserts), 2)
        self.assertEqual([statement[1][2] for statement in sensor_inserts], ["Heart_Rate", "SpO2"])
        self.assertTrue(all(statement[1][6] == "Questionable" for statement in sensor_inserts))
        stored_waveform = json.loads(insert[1][11])
        self.assertEqual(len(stored_waveform), 26)
        self.assertEqual(stored_waveform[0][0], 0)
        self.assertEqual(stored_waveform[-1][0], 99)
        self.assertEqual(insert[1][13:16], (72, 97, "Estimate_Available"))
        self.assertEqual(insert[1][16:19], (40, 0, 0))
        self.assertIn("UPDATE devices SET last_seen_at", heartbeat[0])

    def test_no_contact_suppresses_both_estimates(self):
        result, cursor = self._call_with_fake_db(make_window(ir_baseline=10_000))

        self.assertEqual(result["ppg_quality_status"], "No_Contact")
        insert = cursor.statements[0][1]
        self.assertIsNone(insert[13])
        self.assertIsNone(insert[14])

    def test_motion_heuristic_suppresses_estimates(self):
        result, cursor = self._call_with_fake_db(make_window(accel_x_peak=1_000))

        self.assertEqual(result["ppg_quality_status"], "Motion_Affected")
        insert = cursor.statements[0][1]
        self.assertIsNone(insert[13])
        self.assertIsNone(insert[14])
        self.assertEqual(insert[16], 2_000)

    def test_invalid_algorithm_range_is_suppressed(self):
        result, cursor = self._call_with_fake_db(make_window(pulse=250, spo2=None))

        self.assertEqual(result["ppg_quality_status"], "Poor_Signal")
        insert = cursor.statements[0][1]
        self.assertIsNone(insert[13])
        self.assertIsNone(insert[14])

    def test_partial_estimate_is_marked_as_partial(self):
        result, cursor = self._call_with_fake_db(make_window(pulse=72, spo2=None))

        self.assertEqual(result["ppg_quality_status"], "Partial_Estimate")
        insert = cursor.statements[0][1]
        self.assertEqual(insert[13], 72)
        self.assertIsNone(insert[14])

    def test_duplicate_window_is_idempotent_and_refreshes_heartbeat(self):
        result, cursor = self._call_with_fake_db(make_window(), duplicate=True)

        self.assertEqual(result["status"], "duplicate_ignored")
        self.assertEqual(len(cursor.statements), 2)
        self.assertIn("UPDATE devices SET last_seen_at", cursor.statements[1][0])

    def test_stale_timestamp_rejected_before_database_access(self):
        stale = make_window(end_ms=1_700_000_000_000)
        with patch.object(main, "get_conn", side_effect=AssertionError("database must not be opened")):
            with self.assertRaises(HTTPException) as caught:
                main.ingest_ppg_window(stale, "synthetic-device-key")
        self.assertEqual(caught.exception.status_code, 422)

    def test_inconsistent_window_duration_rejected_before_database_access(self):
        reading = make_window()
        reading.window_start_ms = reading.measured_at_ms - 10_000
        with patch.object(main, "get_conn", side_effect=AssertionError("database must not be opened")):
            with self.assertRaises(HTTPException) as caught:
                main.ingest_ppg_window(reading, "synthetic-device-key")
        self.assertEqual(caught.exception.status_code, 422)

    def test_window_with_wrong_sample_count_is_rejected_by_request_model(self):
        values = make_window().model_dump()
        values["samples"] = values["samples"][:-1]
        with self.assertRaises(ValidationError):
            main.PpgWindowIn(**values)

    def test_device_authentication_failure_prevents_insert(self):
        cursor = FakeCursor()
        with patch.object(main, "get_conn", return_value=FakeConnection(cursor)), patch.object(
            main, "_authenticate_device", side_effect=HTTPException(status_code=401, detail="Invalid device credentials")
        ):
            with self.assertRaises(HTTPException) as caught:
                main.ingest_ppg_window(make_window(), None)

        self.assertEqual(caught.exception.status_code, 401)
        self.assertEqual(cursor.statements, [])

    def test_migration_is_additive_and_scoped_to_the_test_schema(self):
        migration = (PROJECT_ROOT / "database" / "migrations" / "test_only" / "2026-11-23-ppg-window-estimates.sql").read_text(encoding="utf-8")

        self.assertIn("USE `careloop_repair_test`", migration)
        self.assertIn("ALTER TABLE `raw_sensor_readings`", migration)
        self.assertIn("ALGORITHM=INSTANT", migration)
        self.assertIn("ADD COLUMN `ppg_waveform_json` json DEFAULT NULL", migration)
        self.assertIn("ADD COLUMN `experimental_pulse_bpm`", migration)
        self.assertNotRegex(migration, r"(?im)^\s*(DROP|TRUNCATE|DELETE|UPDATE|REPLACE|CALL)\b")
        self.assertNotIn("USE `careloop`", migration)


if __name__ == "__main__":
    unittest.main()
