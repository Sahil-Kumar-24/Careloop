import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import pymysql
from fastapi import HTTPException

from backend.app import main


class FakeCursor:
    def __init__(self, duplicate=False):
        self.duplicate = duplicate
        self.statements = []
        self.lastrowid = 81

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, query, params=None):
        self.statements.append((query, params))
        if self.duplicate and query.lstrip().startswith("INSERT INTO raw_sensor_readings"):
            raise pymysql.err.IntegrityError(1062, "duplicate test key")


class FakeConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def cursor(self):
        return self.fake_cursor


def make_reading(measured_at_ms):
    return main.RawSensorReadingIn(
        device_id="DEMO-ESP32-RAW-01",
        measured_at_ms=measured_at_ms,
        ir_count=125000,
        red_count=98000,
        accel_x_raw=-120,
        accel_y_raw=88,
        accel_z_raw=16320,
    )


class RawSensorIngestionTests(unittest.TestCase):
    @staticmethod
    def now_ms():
        return int(datetime.now(timezone.utc).timestamp() * 1000)

    def test_valid_raw_reading_stores_raw_fields_and_heartbeat(self):
        cursor = FakeCursor()
        with patch.object(main, "get_conn", return_value=FakeConnection(cursor)), patch.object(
            main, "_authenticate_device", return_value=17
        ):
            result = main.ingest_raw_sensor_reading(make_reading(self.now_ms()), "synthetic-key")

        self.assertEqual(result, {"status": "stored", "raw_reading_id": 81})
        insert, heartbeat = cursor.statements
        self.assertIn("INSERT INTO raw_sensor_readings", insert[0])
        self.assertEqual(insert[1][0:2], (17, "DEMO-ESP32-RAW-01"))
        self.assertIn("UPDATE devices SET last_seen_at", heartbeat[0])
        self.assertEqual(heartbeat[1], ("DEMO-ESP32-RAW-01", 17))

    def test_extreme_timestamp_is_rejected_before_database_access(self):
        with patch.object(main, "get_conn", side_effect=AssertionError("database must not be opened")):
            with self.assertRaises(HTTPException) as caught:
                main.ingest_raw_sensor_reading(make_reading(2**80), "synthetic-key")

        self.assertEqual(caught.exception.status_code, 422)

    def test_duplicate_is_idempotent_and_refreshes_heartbeat(self):
        cursor = FakeCursor(duplicate=True)
        with patch.object(main, "get_conn", return_value=FakeConnection(cursor)), patch.object(
            main, "_authenticate_device", return_value=17
        ):
            result = main.ingest_raw_sensor_reading(make_reading(self.now_ms()), "synthetic-key")

        self.assertEqual(result, {"status": "duplicate_ignored"})
        self.assertEqual(len(cursor.statements), 2)
        self.assertIn("UPDATE devices SET last_seen_at", cursor.statements[1][0])


if __name__ == "__main__":
    unittest.main()
