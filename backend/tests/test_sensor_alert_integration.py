import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from backend.app import main
from backend.app.main import PpgSampleIn, PpgWindowIn
from backend.app.sensor_alert_service import (
    CREATED_EVENT_NOTE,
    RECOVERY_EVENT_NOTE,
    RETRIGGERED_EVENT_NOTE,
    is_raw_ppg_source,
    record_sensor_alert_history,
)


class FakeCursor:
    def __init__(self, device_type="ESP32_Watch"):
        self.device_type = device_type
        self.created_flags = []
        self.active_flags = []
        self.rules = []
        self.last_events = {}
        self.flag_events = []
        self.audit_keys = set()
        self.audit_inserts = []
        self.sensor_inserts = []
        self.updates = []
        self.lastrowid = 0
        self.next_flag_id = 60
        self.rows = []
        self.one = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, params=None):
        sql = " ".join(query.split())
        params = params or ()
        self.rows = []
        self.one = None

        if "INSERT INTO raw_sensor_readings" in sql:
            self.lastrowid = 900
        elif "SELECT device_type FROM devices" in sql:
            self.one = {"device_type": self.device_type}
        elif "INSERT INTO sensor_readings" in sql:
            self.sensor_inserts.append(params)
            self.lastrowid = 1000 + len(self.sensor_inserts)
        elif "SELECT rule_id, rule_type, threshold_value, severity FROM alert_rules" in sql:
            requested_measurement = params[1] if len(params) > 1 else None
            self.rows = [
                rule for rule in self.rules
                if not rule.get("measurement_type") or rule["measurement_type"] == requested_measurement
            ]
        elif "SELECT flag_id FROM flags" in sql:
            requested_rule = params[1] if len(params) > 1 else None
            self.rows = [
                {"flag_id": flag["flag_id"]}
                for flag in self.active_flags
                if flag["rule_id"] == requested_rule
            ]
        elif "INSERT INTO flags" in sql:
            patient_id, rule_id, source_ref_id, reason, severity = params
            flag = {
                "flag_id": self.next_flag_id,
                "rule_id": rule_id,
                "source_ref_id": source_ref_id,
                "reason": reason,
                "severity": severity,
            }
            rule = next(rule for rule in self.rules if rule["rule_id"] == rule_id)
            self.created_flags.append(flag)
            self.active_flags.append({
                "flag_id": self.next_flag_id,
                "rule_id": rule_id,
                "rule_type": rule["rule_type"],
                "measurement_type": rule.get("measurement_type"),
                "threshold_value": rule["threshold_value"],
                "source_ref_id": source_ref_id,
                "patient_id": patient_id,
            })
            self.next_flag_id += 1
        elif "SELECT flag_id, rule_id, reason, severity FROM flags" in sql:
            source_ref_id, *rule_ids = params[1:]
            self.rows = [
                flag for flag in self.created_flags
                if flag.get("source_ref_id") == source_ref_id and flag.get("rule_id") in rule_ids
            ]
        elif "SELECT log_id FROM audit_log" in sql:
            self.one = {"log_id": 1} if tuple(params) in self.audit_keys else None
        elif "SELECT flag_event_id FROM flag_events" in sql:
            flag_id, _note = params
            self.one = {"flag_event_id": 1} if any(
                event["flag_id"] == flag_id
                and event["event_type"] == "Created"
                and event["note"] == _note
                for event in self.flag_events
            ) else None
        elif "SELECT f.flag_id, f.rule_id, r.rule_type, r.threshold_value" in sql:
            requested_measurement = params[1] if len(params) > 1 else None
            self.rows = [
                flag for flag in self.active_flags
                if not flag.get("measurement_type") or flag["measurement_type"] == requested_measurement
            ]
        elif "SELECT event_type, note FROM flag_events" in sql:
            self.one = self.last_events.get(params[0])
        elif "INSERT INTO flag_events" in sql:
            flag_id, note = params
            event_type = "Created" if "'Created'" in sql else "Note"
            event = {"flag_id": flag_id, "event_type": event_type, "note": note}
            self.flag_events.append(event)
            self.last_events[flag_id] = {"event_type": event_type, "note": note}
        elif "INSERT INTO audit_log" in sql:
            device_id, action, flag_id, details = params
            self.audit_keys.add((device_id, action, flag_id))
            self.audit_inserts.append((device_id, action, flag_id, details))
        elif "UPDATE flags SET reason" in sql or "UPDATE devices SET last_seen_at" in sql:
            self.updates.append((sql, params))
            if "UPDATE flags SET reason" in sql:
                reason, flag_id, _patient_id, _source_ref_id = params
                for flag in self.created_flags:
                    if flag["flag_id"] == flag_id:
                        flag["reason"] = reason
        else:
            raise AssertionError(f"Unexpected SQL in isolated unit test: {sql}")

    def fetchone(self):
        return self.one

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def cursor(self):
        return self._cursor


def make_ppg_window(*, pulse=76, spo2=97, ir=82_000, axes=None):
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    axes = axes or (120, -80, 16_000)
    samples = [
        PpgSampleIn(
            ir_count=ir,
            red_count=76_000,
            accel_x_raw=axes[0],
            accel_y_raw=axes[1],
            accel_z_raw=axes[2],
        )
        for _ in range(100)
    ]
    return PpgWindowIn(
        device_id="CL-ESP32-DEMO-01",
        window_start_ms=now_ms - 4_000,
        measured_at_ms=now_ms,
        sample_rate_hz=25,
        algorithm_id="MAXREFDES117_MAXIM_25HZ_100",
        samples=samples,
        experimental_pulse_bpm=pulse,
        experimental_spo2_percent=spo2,
    )


class SensorAlertIntegrationTests(unittest.TestCase):
    def test_valid_ppg_estimates_enter_existing_sensor_reading_pipeline(self):
        cursor = FakeCursor(device_type="ESP32_Watch")
        with patch.object(main, "get_conn", return_value=FakeConnection(cursor)), patch.object(
            main, "_authenticate_device", return_value=42
        ):
            response = main.ingest_ppg_window(make_ppg_window(), x_device_key="test-only")

        self.assertEqual(response["ppg_quality_status"], "Estimate_Available")
        self.assertEqual([row[2] for row in cursor.sensor_inserts], ["Heart_Rate", "SpO2"])
        self.assertEqual([row[6] for row in cursor.sensor_inserts], ["Questionable", "Questionable"])
        self.assertTrue(all(item["experimental"] for item in response["derived_readings"]))
        self.assertEqual(response["data_kind"], "raw_ppg_with_experimental_estimates_not_medical_measurements")

    def test_simulator_estimates_remain_labeled_simulated(self):
        cursor = FakeCursor(device_type="Simulator")
        with patch.object(main, "get_conn", return_value=FakeConnection(cursor)), patch.object(
            main, "_authenticate_device", return_value=42
        ):
            response = main.ingest_ppg_window(make_ppg_window(), x_device_key="test-only")

        self.assertEqual([row[6] for row in cursor.sensor_inserts], ["Simulated", "Simulated"])
        self.assertTrue(all(item["quality_status"] == "Simulated" for item in response["derived_readings"]))

    def test_trigger_privilege_error_falls_back_to_raw_window_for_alerts(self):
        import pymysql

        cursor = FakeCursor(device_type="Simulator")
        cursor.rules = [
            {"rule_id": 8, "rule_type": "Reading_Above", "measurement_type": "Heart_Rate", "threshold_value": 70, "severity": "Review_Soon"},
            {"rule_id": 9, "rule_type": "Reading_Below", "measurement_type": "SpO2", "threshold_value": 98, "severity": "Urgent_Review"},
        ]
        original_execute = cursor.execute
        denied_attempts = []

        def fail_sensor_readings_insert(query, params=None):
            if "INSERT INTO sensor_readings" in query:
                denied_attempts.append(query)
                raise pymysql.err.OperationalError(
                    1142,
                    "TRIGGER command denied to test-only account for table 'sensor_readings'",
                )
            return original_execute(query, params)

        cursor.execute = fail_sensor_readings_insert
        with patch.object(main, "get_conn", return_value=FakeConnection(cursor)), patch.object(
            main, "_authenticate_device", return_value=42
        ):
            response = main.ingest_ppg_window(make_ppg_window(), x_device_key="test-only")

        self.assertEqual(response["status"], "stored")
        self.assertEqual(len(denied_attempts), 1)
        self.assertEqual(cursor.sensor_inserts, [])
        self.assertEqual(len(response["derived_readings"]), 2)
        self.assertTrue(all(row["storage_table"] == "raw_sensor_readings" for row in response["derived_readings"]))
        self.assertTrue(all(row["source_ref_id"] == 900 for row in response["derived_readings"]))
        self.assertEqual([row["created_flag_count"] for row in response["derived_readings"]], [1, 1])
        self.assertEqual(len(cursor.created_flags), 2)
        self.assertEqual(len(cursor.flag_events), 2)
        self.assertEqual(len(cursor.audit_inserts), 2)
        self.assertTrue(all(is_raw_ppg_source(flag["reason"]) for flag in cursor.created_flags))
        for _, _, _, detail_json in cursor.audit_inserts:
            self.assertIn('"source_kind":"raw_ppg_window"', detail_json)
            self.assertIn('"raw_reading_id":900', detail_json)

    def test_non_trigger_operational_error_does_not_fall_back(self):
        import pymysql

        cursor = FakeCursor()
        original_execute = cursor.execute

        def fail_with_other_error(query, params=None):
            if "INSERT INTO sensor_readings" in query:
                raise pymysql.err.OperationalError(1142, "INSERT command denied for table 'sensor_readings'")
            return original_execute(query, params)

        cursor.execute = fail_with_other_error
        with patch.object(main, "get_conn", return_value=FakeConnection(cursor)), patch.object(
            main, "_authenticate_device", return_value=42
        ):
            with self.assertRaises(pymysql.err.OperationalError):
                main.ingest_ppg_window(make_ppg_window(), x_device_key="test-only")

    def test_no_contact_and_implausible_spo2_do_not_create_bad_estimates(self):
        cursor = FakeCursor()
        reading = make_ppg_window(pulse=76, spo2=45, ir=10_000)
        with patch.object(main, "get_conn", return_value=FakeConnection(cursor)), patch.object(
            main, "_authenticate_device", return_value=42
        ):
            response = main.ingest_ppg_window(reading, x_device_key="test-only")

        self.assertEqual(response["ppg_quality_status"], "No_Contact")
        self.assertEqual(cursor.sensor_inserts, [])
        self.assertEqual(response["derived_readings"], [])

        spo2_cursor = FakeCursor()
        with patch.object(main, "get_conn", return_value=FakeConnection(spo2_cursor)), patch.object(
            main, "_authenticate_device", return_value=42
        ):
            partial = main.ingest_ppg_window(make_ppg_window(spo2=45), x_device_key="test-only")
        self.assertEqual(partial["ppg_quality_status"], "Partial_Estimate")
        self.assertEqual([row[2] for row in spo2_cursor.sensor_inserts], ["Heart_Rate"])

    def test_duplicate_ppg_window_does_not_duplicate_derived_sensor_rows(self):
        import pymysql

        cursor = FakeCursor()
        original_execute = cursor.execute

        def duplicate_raw_insert(query, params=None):
            if "INSERT INTO raw_sensor_readings" in query:
                raise pymysql.err.IntegrityError(1062, "duplicate")
            return original_execute(query, params)

        cursor.execute = duplicate_raw_insert
        with patch.object(main, "get_conn", return_value=FakeConnection(cursor)), patch.object(
            main, "_authenticate_device", return_value=42
        ):
            response = main.ingest_ppg_window(make_ppg_window(), x_device_key="test-only")

        self.assertEqual(response["status"], "duplicate_ignored")
        self.assertEqual(cursor.sensor_inserts, [])
        self.assertEqual(response["derived_readings"], [])

    def test_existing_readings_endpoint_marks_implausible_values_invalid(self):
        cursor = FakeCursor()
        body = main.ReadingIn(
            device_id="CL-ESP32-DEMO-01",
            measurement_type="Heart_Rate",
            value=251,
            unit="bpm",
            measured_at=int(datetime.now(timezone.utc).timestamp()),
            quality="Good",
        )
        with patch.object(main, "get_conn", return_value=FakeConnection(cursor)), patch.object(
            main, "_authenticate_device", return_value=42
        ):
            response = main.ingest_reading(body, x_device_key="test-only")

        self.assertEqual(response["quality_status"], "Invalid")
        self.assertEqual(cursor.sensor_inserts[0][6], "Invalid")
        self.assertEqual(response["created_flag_count"], 0)

    def test_created_flag_gets_experimental_event_and_audit(self):
        cursor = FakeCursor()
        cursor.rules = [{"rule_id": 8, "rule_type": "Reading_Above", "threshold_value": 70, "severity": "Review_Soon"}]
        cursor.created_flags = [{"flag_id": 55, "rule_id": 8, "source_ref_id": 1001, "reason": "Heart_Rate above limit", "severity": "Review_Soon"}]
        cursor.active_flags = [{"flag_id": 55, "rule_id": 8, "rule_type": "Reading_Above", "threshold_value": 70}]

        result = record_sensor_alert_history(
            cursor,
            patient_id=42,
            device_id="CL-ESP32-DEMO-01",
            sensor_reading_id=1001,
            measurement_type="Heart_Rate",
            measurement_value=76,
            unit="bpm",
        )

        self.assertEqual(result, [55])
        self.assertEqual(len(cursor.flag_events), 1)
        self.assertEqual(cursor.flag_events[0]["event_type"], "Created")
        self.assertEqual(cursor.flag_events[0]["note"], CREATED_EVENT_NOTE)
        self.assertEqual(len(cursor.audit_inserts), 1)
        self.assertIn("experimental estimate", cursor.updates[0][1][0])

    def test_recovery_and_retrigger_notes_are_transition_deduplicated(self):
        cursor = FakeCursor()
        cursor.rules = [{"rule_id": 8, "rule_type": "Reading_Above", "threshold_value": 70, "severity": "Review_Soon"}]
        cursor.active_flags = [{"flag_id": 55, "rule_id": 8, "rule_type": "Reading_Above", "threshold_value": 70}]
        cursor.last_events[55] = {"event_type": "Created", "note": CREATED_EVENT_NOTE}

        kwargs = dict(
            patient_id=42,
            device_id="CL-ESP32-DEMO-01",
            sensor_reading_id=1002,
            measurement_type="Heart_Rate",
            unit="bpm",
        )
        record_sensor_alert_history(cursor, measurement_value=65, **kwargs)
        record_sensor_alert_history(cursor, measurement_value=64, **kwargs)
        self.assertEqual([event["note"] for event in cursor.flag_events], [RECOVERY_EVENT_NOTE])

        record_sensor_alert_history(cursor, measurement_value=75, **kwargs)
        self.assertEqual(
            [event["note"] for event in cursor.flag_events],
            [RECOVERY_EVENT_NOTE, RETRIGGERED_EVENT_NOTE],
        )
        self.assertEqual(len(cursor.audit_inserts), 2)

    def test_missing_trigger_uses_locked_rule_fallback_and_creates_one_flag(self):
        cursor = FakeCursor()
        cursor.rules = [{"rule_id": 9, "rule_type": "Reading_Below", "threshold_value": 55, "severity": "Urgent_Review"}]

        result = record_sensor_alert_history(
            cursor,
            patient_id=42,
            device_id="CL-ESP32-DEMO-01",
            sensor_reading_id=1003,
            measurement_type="Heart_Rate",
            measurement_value=48,
            unit="bpm",
        )

        self.assertEqual(result, [60])
        self.assertEqual(len(cursor.created_flags), 1)
        self.assertIn("experimental estimate", cursor.created_flags[0]["reason"])
        self.assertEqual(len(cursor.flag_events), 1)
        self.assertEqual(cursor.flag_events[0]["event_type"], "Created")
        self.assertEqual(cursor.audit_inserts[0][1], "SENSOR_FLAG_CREATED")

    def test_raw_window_source_ref_scopes_flags_to_current_measurement_rules(self):
        cursor = FakeCursor()
        cursor.rules = [
            {"rule_id": 10, "rule_type": "Reading_Above", "measurement_type": "Heart_Rate", "threshold_value": 70, "severity": "Review_Soon"},
        ]

        result = record_sensor_alert_history(
            cursor,
            patient_id=42,
            device_id="CL-SIM-TEST-01",
            source_ref_id=901,
            source_kind="raw_ppg_window",
            measurement_type="Heart_Rate",
            measurement_value=76,
            unit="bpm",
            quality_status="Simulated",
        )

        self.assertEqual(result, [60])
        self.assertEqual(cursor.created_flags[0]["source_ref_id"], 901)
        self.assertEqual(cursor.audit_inserts[0][1], "SENSOR_FLAG_CREATED")
        self.assertIn('"source_kind":"raw_ppg_window"', cursor.audit_inserts[0][3])
        self.assertTrue(is_raw_ppg_source(cursor.created_flags[0]["reason"]))
        self.assertFalse(is_raw_ppg_source("Heart_Rate reading from sensor_readings"))


if __name__ == "__main__":
    unittest.main()
