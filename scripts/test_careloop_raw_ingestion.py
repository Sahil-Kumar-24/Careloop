"""One guarded real-API smoke test for raw sensor ingestion using synthetic data."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any


TARGET = {
    "CARELOOP_TEST_DB_GUARD": "1",
    "DB_HOST": "127.0.0.1",
    "DB_PORT": "3307",
    "DB_NAME": "careloop_repair_test",
    "PYTHON_DOTENV_DISABLED": "1",
}
DEVICE_ID = "CL-DEMO-SIM-001"
PATIENT_CODE = "CL-DEMO-001"
BASE_URL = "http://127.0.0.1:8000"


class SafeTestFailure(RuntimeError):
    pass


def _assert_target() -> None:
    if any(os.environ.get(name) != value for name, value in TARGET.items()):
        raise SafeTestFailure("Exact guarded test database process environment is required.")
    if os.environ.get("CARELOOP_DISABLE_SCHEDULER") != "1":
        raise SafeTestFailure("Backend scheduler must remain disabled for this check.")
    if not os.environ.get("DB_USER") or not os.environ.get("DB_PASSWORD"):
        raise SafeTestFailure("Explicit process database credentials are required.")


def _http(method: str, path: str, *, body: dict[str, Any] | None = None,
          token: str | None = None, extra_headers: dict[str, str] | None = None):
    headers = {"Accept": "application/json"}
    payload = None
    if body is not None:
        payload = json.dumps(body, separators=(",", ":")).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if extra_headers:
        headers.update(extra_headers)
    request = urllib.request.Request(BASE_URL + path, data=payload, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        raise SafeTestFailure(f"{method} {path} returned HTTP {exc.code}.") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise SafeTestFailure(f"{method} {path} could not reach the local backend ({type(exc).__name__}).") from None


def _login(email_env: str, password_env: str, role: str) -> dict[str, Any]:
    email = os.environ.get(email_env)
    password = os.environ.get(password_env)
    if not email or not password:
        raise SafeTestFailure("Protected synthetic demo login material is missing.")
    status, response = _http("POST", "/auth/login", body={"email": email, "password": password})
    if status != 200 or not response or response.get("role") != role or not response.get("access_token"):
        raise SafeTestFailure(f"Synthetic {role} login did not match the expected role contract.")
    return response


def _counts(cursor, patient_id: int, staff_id: int) -> dict[str, int]:
    cursor.execute(
        """SELECT
             (SELECT COUNT(*) FROM flags WHERE patient_id=%s) AS flags,
             (SELECT COUNT(*) FROM flag_events fe JOIN flags f ON f.flag_id=fe.flag_id WHERE f.patient_id=%s) AS flag_events,
             (SELECT COUNT(*) FROM follow_up_tasks WHERE patient_id=%s) AS tasks,
             (SELECT COUNT(*) FROM escalations e JOIN flags f ON f.flag_id=e.flag_id WHERE f.patient_id=%s) AS escalations,
             (SELECT COUNT(*) FROM device_events WHERE patient_id=%s) AS device_events,
             (SELECT COUNT(*) FROM sensor_readings WHERE patient_id=%s) AS derived_sensor_readings,
             (SELECT COUNT(*) FROM raw_sensor_readings WHERE patient_id=%s) AS raw_readings,
             (SELECT COUNT(*) FROM devices WHERE patient_id=%s) AS devices,
             (SELECT COUNT(*) FROM audit_log
                WHERE actor_type='Staff' AND actor_id=%s AND action='DEVICE_REGISTERED'
                  AND entity_type='device' AND entity_id IS NULL
                  AND JSON_UNQUOTE(JSON_EXTRACT(details,'$.device_id'))=%s
                  AND JSON_UNQUOTE(JSON_EXTRACT(details,'$.patient_id'))=%s) AS registration_audits""",
        (patient_id, patient_id, patient_id, patient_id, patient_id, patient_id, patient_id, patient_id,
         str(staff_id), DEVICE_ID, str(patient_id)),
    )
    return {key: int(value or 0) for key, value in cursor.fetchone().items()}


def _preflight(get_conn, verify_test_db_connection):
    with get_conn() as connection, connection.cursor() as cursor:
        verify_test_db_connection(connection)
        cursor.execute("SELECT patient_id FROM patients WHERE patient_code=%s", (PATIENT_CODE,))
        patient_rows = cursor.fetchall()
        if len(patient_rows) != 1:
            raise SafeTestFailure("Reserved synthetic patient is missing or ambiguous.")
        patient_id = int(patient_rows[0]["patient_id"])
        cursor.execute(
            """SELECT cs.staff_id FROM care_staff cs
               JOIN user_accounts ua ON ua.staff_id=cs.staff_id
               JOIN care_assignments ca ON ca.staff_id=cs.staff_id
               WHERE ua.email=%s AND ua.account_role='Doctor' AND ca.patient_id=%s
                 AND ca.assignment_role='Primary_Doctor' AND ca.ends_at IS NULL""",
            ("demo.doctor@careloop.invalid", patient_id),
        )
        doctor_rows = cursor.fetchall()
        if len(doctor_rows) != 1:
            raise SafeTestFailure("Synthetic Doctor assignment is missing or ambiguous.")
        doctor_id = int(doctor_rows[0]["staff_id"])
        cursor.execute("SELECT COUNT(*) AS n FROM devices WHERE device_id=%s", (DEVICE_ID,))
        device_count = int(cursor.fetchone()["n"])
        cursor.execute("SELECT COUNT(*) AS n FROM raw_sensor_readings WHERE device_id=%s", (DEVICE_ID,))
        raw_count = int(cursor.fetchone()["n"])
        if device_count or raw_count:
            raise SafeTestFailure("Reserved synthetic device identifier is already occupied; no test writes were made.")
        baseline = _counts(cursor, patient_id, doctor_id)
        if baseline["registration_audits"]:
            raise SafeTestFailure("A registration audit already exists for the reserved device identifier.")
        return patient_id, doctor_id, baseline


def _cleanup(get_conn, verify_test_db_connection, *, patient_id: int, doctor_id: int,
             device_key: str, raw_reading_id: int | None, payload: dict[str, Any]) -> None:
    from backend.app.device_auth import hash_device_key

    with get_conn() as connection, connection.cursor() as cursor:
        verify_test_db_connection(connection)
        cursor.execute(
            """SELECT device_id, patient_id, api_key_hash FROM devices
               WHERE device_id=%s AND patient_id=%s FOR UPDATE""",
            (DEVICE_ID, patient_id),
        )
        device = cursor.fetchall()
        cursor.execute(
            """SELECT log_id FROM audit_log
               WHERE actor_type='Staff' AND actor_id=%s AND action='DEVICE_REGISTERED'
                 AND entity_type='device' AND entity_id IS NULL
                 AND JSON_UNQUOTE(JSON_EXTRACT(details,'$.device_id'))=%s
                 AND JSON_UNQUOTE(JSON_EXTRACT(details,'$.patient_id'))=%s
                 AND JSON_UNQUOTE(JSON_EXTRACT(details,'$.device_type'))='Simulator'
               FOR UPDATE""",
            (str(doctor_id), DEVICE_ID, str(patient_id)),
        )
        audits = cursor.fetchall()
        cursor.execute("SELECT raw_reading_id, measured_at_utc, ir_count, red_count, accel_x_raw, accel_y_raw, accel_z_raw FROM raw_sensor_readings WHERE device_id=%s AND patient_id=%s FOR UPDATE", (DEVICE_ID, patient_id))
        readings = cursor.fetchall()
        cursor.execute("SELECT COUNT(*) AS n FROM device_events WHERE device_id=%s AND patient_id=%s", (DEVICE_ID, patient_id))
        events = int(cursor.fetchone()["n"])
        if len(device) != 1 or device[0]["api_key_hash"] != hash_device_key(device_key):
            raise SafeTestFailure("Cleanup ownership check failed for the synthetic device; no cleanup writes were made.")
        if len(audits) != 1 or events:
            raise SafeTestFailure("Cleanup ownership check failed for audit/event records; no cleanup writes were made.")
        if raw_reading_id is None:
            if readings:
                raise SafeTestFailure("An unowned raw row exists; no cleanup writes were made.")
        elif (len(readings) != 1 or int(readings[0]["raw_reading_id"]) != raw_reading_id or
              int(readings[0]["ir_count"]) != payload["ir_count"] or
              int(readings[0]["red_count"]) != payload["red_count"] or
              int(readings[0]["accel_x_raw"]) != payload["accel_x_raw"] or
              int(readings[0]["accel_y_raw"]) != payload["accel_y_raw"] or
              int(readings[0]["accel_z_raw"]) != payload["accel_z_raw"]):
            raise SafeTestFailure("Cleanup ownership check failed for raw readings; no cleanup writes were made.")

        if readings:
            verify_test_db_connection(connection)
            cursor.execute("DELETE FROM raw_sensor_readings WHERE raw_reading_id=%s AND device_id=%s AND patient_id=%s", (raw_reading_id, DEVICE_ID, patient_id))
            if cursor.rowcount != 1:
                raise SafeTestFailure("Exact raw-reading cleanup did not affect one row.")
        verify_test_db_connection(connection)
        cursor.execute("DELETE FROM audit_log WHERE log_id=%s AND actor_id=%s AND action='DEVICE_REGISTERED' AND entity_type='device' AND entity_id IS NULL", (int(audits[0]["log_id"]), str(doctor_id)))
        if cursor.rowcount != 1:
            raise SafeTestFailure("Exact registration-audit cleanup did not affect one row.")
        verify_test_db_connection(connection)
        cursor.execute("DELETE FROM devices WHERE device_id=%s AND patient_id=%s AND api_key_hash=%s", (DEVICE_ID, patient_id, hash_device_key(device_key)))
        if cursor.rowcount != 1:
            raise SafeTestFailure("Exact synthetic-device cleanup did not affect one row.")

    with get_conn() as connection, connection.cursor() as cursor:
        verify_test_db_connection(connection)
        cursor.execute("SELECT (SELECT COUNT(*) FROM devices WHERE device_id=%s) AS devices, (SELECT COUNT(*) FROM raw_sensor_readings WHERE device_id=%s) AS readings, (SELECT COUNT(*) FROM audit_log WHERE action='DEVICE_REGISTERED' AND JSON_UNQUOTE(JSON_EXTRACT(details,'$.device_id'))=%s) AS audits", (DEVICE_ID, DEVICE_ID, DEVICE_ID))
        left = cursor.fetchone()
        if any(int(value) != 0 for value in left.values()):
            raise SafeTestFailure("Post-cleanup verification found a synthetic device, reading or audit row.")


def _verify_api_and_database(get_conn, verify_test_db_connection, *, patient_id: int,
                             doctor_id: int, baseline: dict[str, int], raw_reading_id: int,
                             sample: dict[str, Any], patient_token: str, doctor_token: str) -> None:
    status, patient_data = _http(
        "GET", "/patient/me/raw-readings?limit=100", token=patient_token
    )
    if status != 200 or patient_data.get("data_kind") != "raw_sensor_values_not_clinical_vitals":
        raise SafeTestFailure("Patient raw-reading endpoint did not return its raw-data contract.")
    patient_rows = [row for row in patient_data.get("readings", []) if row.get("device_id") == DEVICE_ID]
    if len(patient_rows) != 1 or int(patient_rows[0].get("raw_reading_id") or 0) != raw_reading_id:
        raise SafeTestFailure("Patient raw-reading endpoint did not show exactly the inserted synthetic sample.")

    status, staff_data = _http(
        "GET", f"/staff/patients/{patient_id}/raw-readings?limit=100", token=doctor_token
    )
    if status != 200 or staff_data.get("data_kind") != "raw_sensor_values_not_clinical_vitals":
        raise SafeTestFailure("Staff raw-reading endpoint did not return its raw-data contract.")
    staff_rows = [row for row in staff_data.get("readings", []) if row.get("device_id") == DEVICE_ID]
    if len(staff_rows) != 1 or int(staff_rows[0].get("raw_reading_id") or 0) != raw_reading_id:
        raise SafeTestFailure("Staff raw-reading endpoint did not show exactly the inserted synthetic sample.")

    with get_conn() as connection, connection.cursor() as cursor:
        verify_test_db_connection(connection)
        current = _counts(cursor, patient_id, doctor_id)
        for name in ("flags", "flag_events", "tasks", "escalations", "device_events", "derived_sensor_readings"):
            if current[name] != baseline[name]:
                raise SafeTestFailure(f"Unexpected side effect detected in patient-scoped {name}.")
        if current["raw_readings"] != baseline["raw_readings"] + 1:
            raise SafeTestFailure("Expected exactly one raw reading after the duplicate retry.")
        if current["devices"] != baseline["devices"] + 1:
            raise SafeTestFailure("Expected exactly one new synthetic simulator device.")
        if current["registration_audits"] != baseline["registration_audits"] + 1:
            raise SafeTestFailure("Expected exactly one device-registration audit entry.")

        cursor.execute(
            """SELECT measured_at_utc, ir_count, red_count, accel_x_raw, accel_y_raw, accel_z_raw
               FROM raw_sensor_readings WHERE raw_reading_id=%s AND device_id=%s AND patient_id=%s""",
            (raw_reading_id, DEVICE_ID, patient_id),
        )
        row = cursor.fetchone()
        if not row or any(int(row[key]) != int(sample[key]) for key in (
            "ir_count", "red_count", "accel_x_raw", "accel_y_raw", "accel_z_raw"
        )):
            raise SafeTestFailure("Stored raw sensor fields do not match the synthetic request.")
        cursor.execute(
            "SELECT last_seen_at FROM devices WHERE device_id=%s AND patient_id=%s",
            (DEVICE_ID, patient_id),
        )
        device = cursor.fetchone()
        if not device or device["last_seen_at"] is None:
            raise SafeTestFailure("The simulator device heartbeat was not updated.")


def run() -> None:
    _assert_target()
    from backend.app.db import get_conn
    from backend.app.db_guard import verify_test_db_connection

    patient_id, doctor_id, baseline = _preflight(get_conn, verify_test_db_connection)
    patient_login = _login("CARELOOP_DEMO_PATIENT_EMAIL", "CARELOOP_DEMO_PATIENT_PASSWORD", "Patient")
    doctor_login = _login("CARELOOP_DEMO_DOCTOR_EMAIL", "CARELOOP_DEMO_DOCTOR_PASSWORD", "Doctor")
    if int(patient_login.get("patient_id") or 0) != patient_id or int(doctor_login.get("staff_id") or 0) != doctor_id:
        raise SafeTestFailure("Synthetic login ownership does not match the reserved test patient/staff.")

    health_status, health = _http("GET", "/health")
    if health_status != 200 or not health or health.get("database") != "careloop_repair_test" or health.get("status") != "healthy":
        raise SafeTestFailure("Backend health did not report the isolated test database.")

    registered = False
    registration_attempted = False
    device_key: str | None = None
    raw_reading_id: int | None = None
    sample_time_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    sample = {
        "device_id": DEVICE_ID,
        "measured_at_ms": sample_time_ms,
        "ir_count": 123456,
        "red_count": 76543,
        "accel_x_raw": 12,
        "accel_y_raw": -34,
        "accel_z_raw": 16384,
    }
    test_error: str | None = None
    try:
        registration_attempted = True
        status, response = _http(
            "POST", f"/staff/patients/{patient_id}/devices",
            body={"device_id": DEVICE_ID, "device_type": "Simulator"},
            token=doctor_login["access_token"],
        )
        if response and isinstance(response.get("api_key"), str):
            device_key = response["api_key"]
            registered = True
        if status != 201 or not response or response.get("status") != "registered" or response.get("patient_id") != patient_id:
            raise SafeTestFailure("Synthetic device registration response did not match the endpoint contract.")
        if not isinstance(device_key, str) or len(device_key) < 32:
            raise SafeTestFailure("Device registration did not return a one-time high-entropy key.")

        first_status, first = _http(
            "POST", "/device/raw-readings", body=sample,
            extra_headers={"X-Device-Key": device_key},
        )
        if first_status != 201 or not first or first.get("status") != "stored" or not first.get("raw_reading_id"):
            raise SafeTestFailure("First raw ingestion response did not report a stored reading.")
        raw_reading_id = int(first["raw_reading_id"])

        retry_status, retry = _http(
            "POST", "/device/raw-readings", body=sample,
            extra_headers={"X-Device-Key": device_key},
        )
        if retry_status != 201 or not retry or retry.get("status") != "duplicate_ignored":
            raise SafeTestFailure("Repeated raw sample was not handled idempotently.")

        _verify_api_and_database(
            get_conn, verify_test_db_connection, patient_id=patient_id, doctor_id=doctor_id,
            baseline=baseline, raw_reading_id=raw_reading_id, sample=sample,
            patient_token=patient_login["access_token"], doctor_token=doctor_login["access_token"],
        )
    except SafeTestFailure as exc:
        test_error = str(exc)
    except Exception as exc:
        test_error = f"Unexpected {type(exc).__name__} during the API check."

    # Cleanup can only delete the exact device whose returned key proves test ownership.
    cleanup_error: str | None = None
    if registered and device_key:
        try:
            _cleanup(get_conn, verify_test_db_connection, patient_id=patient_id, doctor_id=doctor_id,
                     device_key=device_key, raw_reading_id=raw_reading_id, payload=sample)
        except SafeTestFailure as exc:
            cleanup_error = str(exc)
    elif registration_attempted:
        # No response key means ownership cannot be proved. Inspect exact reserved identifiers only.
        with get_conn() as connection, connection.cursor() as cursor:
            verify_test_db_connection(connection)
            cursor.execute("SELECT (SELECT COUNT(*) FROM devices WHERE device_id=%s) AS devices, (SELECT COUNT(*) FROM raw_sensor_readings WHERE device_id=%s) AS readings, (SELECT COUNT(*) FROM audit_log WHERE action='DEVICE_REGISTERED' AND JSON_UNQUOTE(JSON_EXTRACT(details,'$.device_id'))=%s) AS audits", (DEVICE_ID, DEVICE_ID, DEVICE_ID))
            residual = cursor.fetchone()
        if any(int(value) for value in residual.values()):
            cleanup_error = "Registration response was unavailable and exact test-row ownership could not be proven; rows were left untouched."

    if cleanup_error:
        raise SafeTestFailure(f"{test_error or 'Raw ingestion check stopped.'} Cleanup stopped: {cleanup_error}")
    if test_error:
        raise SafeTestFailure(test_error)
    print("Synthetic Doctor login: PASS")
    print("Device registration and one-time device-key delivery: PASS (key not printed)")
    print("Raw sample insertion and idempotent duplicate retry: PASS")
    print("Patient/staff raw-reading endpoints, device heartbeat, and no-clinical-side-effect checks: PASS")
    print("Exact synthetic raw row, device, and registration audit cleanup: PASS")


if __name__ == "__main__":
    try:
        run()
    except SafeTestFailure as exc:
        print(f"Raw sensor API integration: FAILED - {exc}")
        sys.exit(1)
    except Exception as exc:
        print(f"Raw sensor API integration: FAILED - {type(exc).__name__}")
        sys.exit(1)
