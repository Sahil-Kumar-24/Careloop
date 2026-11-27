"""One guarded API lifecycle check against a uniquely synthetic flag."""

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
BASE_URL = "http://127.0.0.1:8000"


class SafeTestFailure(RuntimeError):
    pass


def _assert_target() -> None:
    if any(os.environ.get(key) != value for key, value in TARGET.items()):
        raise SafeTestFailure("Exact guarded isolated database process environment is required.")
    if os.environ.get("CARELOOP_DISABLE_SCHEDULER") != "1":
        raise SafeTestFailure("Scheduler must remain disabled during API integration checks.")
    if not os.environ.get("DB_USER") or not os.environ.get("DB_PASSWORD"):
        raise SafeTestFailure("Explicit process database credentials are required.")


def _http(method: str, path: str, *, body: dict[str, Any] | None = None,
          token: str | None = None, expected_error: int | None = None):
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body, separators=(",", ":")).encode("utf-8")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(BASE_URL + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        if expected_error == exc.code:
            try:
                return exc.code, json.loads(exc.read())
            except Exception:
                return exc.code, None
        raise SafeTestFailure(f"{method} {path} returned HTTP {exc.code}.") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise SafeTestFailure(f"{method} {path} could not reach the local backend ({type(exc).__name__}).") from None


def _login(email: str, password_env: str, role: str) -> dict[str, Any]:
    password = os.environ.get(password_env)
    if not password:
        raise SafeTestFailure("Protected synthetic login material is missing.")
    status, response = _http("POST", "/auth/login", body={"email": email, "password": password})
    if status != 200 or not response or response.get("role") != role or not response.get("access_token"):
        raise SafeTestFailure(f"Synthetic {role} login did not match its expected contract.")
    return response


def _baseline(cursor, patient_id: int) -> dict[str, int]:
    cursor.execute(
        """SELECT
             (SELECT COUNT(*) FROM flags WHERE patient_id=%s) AS flags,
             (SELECT COUNT(*) FROM flag_events fe JOIN flags f ON f.flag_id=fe.flag_id WHERE f.patient_id=%s) AS flag_events,
             (SELECT COUNT(*) FROM follow_up_tasks WHERE patient_id=%s) AS tasks,
             (SELECT COUNT(*) FROM escalations e JOIN flags f ON f.flag_id=e.flag_id WHERE f.patient_id=%s) AS escalations""",
        (patient_id, patient_id, patient_id, patient_id),
    )
    return {key: int(value or 0) for key, value in cursor.fetchone().items()}


def _preflight(get_conn, verify_test_db_connection):
    with get_conn() as connection, connection.cursor() as cursor:
        verify_test_db_connection(connection)
        cursor.execute("SELECT patient_id FROM patients WHERE patient_code=%s", ("CL-DEMO-001",))
        patient_rows = cursor.fetchall()
        if len(patient_rows) != 1:
            raise SafeTestFailure("Synthetic patient is missing or ambiguous.")
        patient_id = int(patient_rows[0]["patient_id"])
        staff = {}
        for email, role in (("demo.doctor@careloop.invalid", "Doctor"), ("demo.nurse@careloop.invalid", "Nurse")):
            cursor.execute(
                """SELECT cs.staff_id FROM care_staff cs
                   JOIN user_accounts ua ON ua.staff_id=cs.staff_id
                   JOIN care_assignments ca ON ca.staff_id=cs.staff_id
                   WHERE ua.email=%s AND ua.account_role=%s AND ca.patient_id=%s AND ca.ends_at IS NULL
                     AND ca.assignment_role=%s""",
                (email, role, patient_id, "Primary_Doctor" if role == "Doctor" else "Nurse"),
            )
            rows = cursor.fetchall()
            if len(rows) != 1:
                raise SafeTestFailure(f"Synthetic {role} assignment is missing or ambiguous.")
            staff[role] = int(rows[0]["staff_id"])
        baseline = _baseline(cursor, patient_id)
        return patient_id, staff, baseline


def _verify_flag(connection, cursor, flag_id: int, patient_id: int, *, status: str,
                 expected_events: int, expected_audits: int):
    cursor.execute("SELECT status, severity, source_type, reason, owner_staff_id, acknowledged_by_staff_id, resolved_by_staff_id, resolution_code, resolution_note FROM flags WHERE flag_id=%s AND patient_id=%s", (flag_id, patient_id))
    flag = cursor.fetchone()
    if not flag or flag["status"] != status or flag["severity"] != "Review_Soon" or flag["source_type"] != "Device":
        raise SafeTestFailure(f"Flag state did not match expected {status} lifecycle state.")
    cursor.execute("SELECT flag_event_id, event_type, staff_id, note FROM flag_events WHERE flag_id=%s ORDER BY flag_event_id", (flag_id,))
    events = cursor.fetchall()
    if len(events) != expected_events:
        raise SafeTestFailure("Flag event count did not match the expected lifecycle step.")
    cursor.execute("SELECT log_id, action, actor_id, details FROM audit_log WHERE entity_type='flag' AND entity_id=%s ORDER BY log_id", (flag_id,))
    audits = cursor.fetchall()
    if len(audits) != expected_audits:
        raise SafeTestFailure("Flag audit count did not match the expected lifecycle step.")
    cursor.execute("SELECT COUNT(*) AS n FROM follow_up_tasks WHERE flag_id=%s", (flag_id,))
    if int(cursor.fetchone()["n"]) != 0:
        raise SafeTestFailure("A follow-up task was created although create_task=false.")
    cursor.execute("SELECT COUNT(*) AS n FROM escalations WHERE flag_id=%s", (flag_id,))
    if int(cursor.fetchone()["n"]) != 0:
        raise SafeTestFailure("An unexpected escalation was created for the synthetic flag.")
    return flag, events, audits


def _cleanup(get_conn, verify_test_db_connection, *, flag_id: int, patient_id: int,
             reason: str, nurse_id: int, doctor_id: int) -> None:
    allowed_events = {"Acknowledged", "Assigned", "Resolved"}
    allowed_actions = {"FLAG_ACKNOWLEDGED", "FLAG_ASSIGNED", "FLAG_RESOLVED"}
    with get_conn() as connection, connection.cursor() as cursor:
        verify_test_db_connection(connection)
        cursor.execute("SELECT patient_id, source_type, severity, status, reason FROM flags WHERE flag_id=%s FOR UPDATE", (flag_id,))
        flags = cursor.fetchall()
        cursor.execute("SELECT flag_event_id, event_type, staff_id, note FROM flag_events WHERE flag_id=%s FOR UPDATE", (flag_id,))
        events = cursor.fetchall()
        cursor.execute("SELECT log_id, action, actor_id FROM audit_log WHERE entity_type='flag' AND entity_id=%s FOR UPDATE", (flag_id,))
        audits = cursor.fetchall()
        cursor.execute("SELECT COUNT(*) AS n FROM follow_up_tasks WHERE flag_id=%s", (flag_id,))
        task_count = int(cursor.fetchone()["n"])
        cursor.execute("SELECT COUNT(*) AS n FROM escalations WHERE flag_id=%s", (flag_id,))
        escalation_count = int(cursor.fetchone()["n"])

        if len(flags) != 1 or flags[0]["patient_id"] != patient_id or flags[0]["source_type"] != "Device" or flags[0]["severity"] != "Review_Soon" or flags[0]["reason"] != reason:
            raise SafeTestFailure("Exact flag ownership could not be verified; cleanup stopped.")
        if any(event["event_type"] not in allowed_events for event in events):
            raise SafeTestFailure("Unexpected flag event found; cleanup stopped.")
        if any(audit["action"] not in allowed_actions for audit in audits):
            raise SafeTestFailure("Unexpected flag audit action found; cleanup stopped.")
        if task_count or escalation_count:
            raise SafeTestFailure("Unexpected task/escalation exists; cleanup stopped without deleting it.")
        for event in events:
            expected_staff = doctor_id if event["event_type"] == "Resolved" else nurse_id
            if int(event["staff_id"] or 0) != expected_staff:
                raise SafeTestFailure("Flag event actor did not match the synthetic test; cleanup stopped.")
        expected_actor = {"FLAG_ACKNOWLEDGED": str(nurse_id), "FLAG_ASSIGNED": str(nurse_id), "FLAG_RESOLVED": str(doctor_id)}
        if any(audit["actor_id"] != expected_actor[audit["action"]] for audit in audits):
            raise SafeTestFailure("Flag audit actor did not match the synthetic test; cleanup stopped.")

        for event in events:
            verify_test_db_connection(connection)
            cursor.execute("DELETE FROM flag_events WHERE flag_event_id=%s AND flag_id=%s", (event["flag_event_id"], flag_id))
            if cursor.rowcount != 1:
                raise SafeTestFailure("Exact flag-event cleanup did not affect one row.")
        for audit in audits:
            verify_test_db_connection(connection)
            cursor.execute("DELETE FROM audit_log WHERE log_id=%s AND entity_type='flag' AND entity_id=%s", (audit["log_id"], flag_id))
            if cursor.rowcount != 1:
                raise SafeTestFailure("Exact flag-audit cleanup did not affect one row.")
        verify_test_db_connection(connection)
        cursor.execute("DELETE FROM flags WHERE flag_id=%s AND patient_id=%s AND source_type='Device' AND severity='Review_Soon' AND reason=%s", (flag_id, patient_id, reason))
        if cursor.rowcount != 1:
            raise SafeTestFailure("Exact synthetic flag cleanup did not affect one row.")

    with get_conn() as connection, connection.cursor() as cursor:
        verify_test_db_connection(connection)
        cursor.execute("SELECT (SELECT COUNT(*) FROM flags WHERE flag_id=%s) AS flags, (SELECT COUNT(*) FROM flag_events WHERE flag_id=%s) AS events, (SELECT COUNT(*) FROM audit_log WHERE entity_type='flag' AND entity_id=%s) AS audits", (flag_id, flag_id, flag_id))
        if any(int(value) for value in cursor.fetchone().values()):
            raise SafeTestFailure("Post-cleanup verification found rows belonging to the synthetic flag.")


def run() -> None:
    _assert_target()
    from backend.app.db import get_conn
    from backend.app.db_guard import verify_test_db_connection

    patient_id, staff, baseline = _preflight(get_conn, verify_test_db_connection)
    doctor = _login("demo.doctor@careloop.invalid", "CARELOOP_DEMO_DOCTOR_PASSWORD", "Doctor")
    nurse = _login("demo.nurse@careloop.invalid", "CARELOOP_DEMO_NURSE_PASSWORD", "Nurse")
    if int(doctor.get("staff_id") or 0) != staff["Doctor"] or int(nurse.get("staff_id") or 0) != staff["Nurse"]:
        raise SafeTestFailure("Synthetic login staff identities do not match the database assignments.")

    reason = "SYNTHETIC API FLAG LIFECYCLE " + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    flag_id: int | None = None
    test_error: str | None = None
    try:
        with get_conn() as connection, connection.cursor() as cursor:
            verify_test_db_connection(connection)
            cursor.execute("SELECT COUNT(*) AS n FROM flags WHERE patient_id=%s AND reason=%s", (patient_id, reason))
            if int(cursor.fetchone()["n"]) != 0:
                raise SafeTestFailure("Unique synthetic flag reason unexpectedly exists; no fixture write made.")
            verify_test_db_connection(connection)
            cursor.execute(
                """INSERT INTO flags (patient_id, source_type, source_ref_id, reason, severity, status)
                   VALUES (%s, 'Device', NULL, %s, 'Review_Soon', 'Open')""",
                (patient_id, reason),
            )
            flag_id = int(cursor.lastrowid)

        status, acknowledged = _http(
            "POST", f"/staff/flags/{flag_id}/acknowledge",
            body={"note": "Synthetic API acknowledgement", "create_task": False},
            token=nurse["access_token"],
        )
        if status != 200 or acknowledged.get("status") != "acknowledged" or int(acknowledged.get("staff_id") or 0) != staff["Nurse"]:
            raise SafeTestFailure("Acknowledgement response did not match the endpoint contract.")

        status, assigned = _http(
            "POST", f"/staff/flags/{flag_id}/assign",
            body={"target_staff_id": staff["Doctor"], "note": "Synthetic API assignment"},
            token=nurse["access_token"],
        )
        if status != 200 or assigned.get("status") != "assigned" or int(assigned.get("target_staff_id") or 0) != staff["Doctor"]:
            raise SafeTestFailure("Assignment response did not match the endpoint contract.")

        # The old Nurse Call value must be rejected cleanly without changing state.
        status, _ = _http(
            "POST", f"/staff/flags/{flag_id}/resolve",
            body={"resolution_code": "Phone_Resolved", "resolution_note": "Synthetic invalid code"},
            token=doctor["access_token"], expected_error=400,
        )
        if status != 400:
            raise SafeTestFailure("Obsolete Phone_Resolved value was not rejected with HTTP 400.")

        from backend.app.db import get_conn as db_connection
        with db_connection() as connection, connection.cursor() as cursor:
            verify_test_db_connection(connection)
            _verify_flag(connection, cursor, flag_id, patient_id, status="Acknowledged", expected_events=2, expected_audits=2)
            cursor.execute("SELECT resolution_code FROM flags WHERE flag_id=%s", (flag_id,))
            if cursor.fetchone()["resolution_code"] is not None:
                raise SafeTestFailure("Rejected resolution code altered the synthetic flag.")

        status, resolved = _http(
            "POST", f"/staff/flags/{flag_id}/resolve",
            body={"resolution_code": "Device_Or_Data_Issue", "resolution_note": "Synthetic device data review"},
            token=doctor["access_token"],
        )
        if status != 200 or resolved.get("status") != "resolved" or int(resolved.get("staff_id") or 0) != staff["Doctor"]:
            raise SafeTestFailure("Resolution response did not match the endpoint contract.")

        with get_conn() as connection, connection.cursor() as cursor:
            verify_test_db_connection(connection)
            flag, events, audits = _verify_flag(connection, cursor, flag_id, patient_id, status="Resolved", expected_events=3, expected_audits=3)
            expected_events = [("Acknowledged", staff["Nurse"], "Synthetic API acknowledgement"),
                               ("Assigned", staff["Nurse"], "Synthetic API assignment"),
                               ("Resolved", staff["Doctor"], "Synthetic device data review")]
            if [(event["event_type"], int(event["staff_id"]), event["note"]) for event in events] != expected_events:
                raise SafeTestFailure("Flag lifecycle events did not match the expected actors/notes.")
            if flag["acknowledged_by_staff_id"] != staff["Nurse"] or flag["owner_staff_id"] != staff["Doctor"] or flag["resolved_by_staff_id"] != staff["Doctor"] or flag["resolution_code"] != "Device_Or_Data_Issue" or flag["resolution_note"] != "Synthetic device data review":
                raise SafeTestFailure("Final flag lifecycle fields did not match expected values.")
            expected_actions = ["FLAG_ACKNOWLEDGED", "FLAG_ASSIGNED", "FLAG_RESOLVED"]
            if [audit["action"] for audit in audits] != expected_actions:
                raise SafeTestFailure("Flag audit actions did not match the expected lifecycle.")
            for audit in audits:
                details = audit["details"]
                if isinstance(details, str):
                    details = json.loads(details)
                if audit["action"] == "FLAG_ACKNOWLEDGED" and (
                    "create_task" not in details or details.get("create_task") not in (False, 0)
                ):
                    raise SafeTestFailure("Acknowledgement audit did not record create_task=false.")
                if audit["action"] == "FLAG_ASSIGNED" and (
                    int(details.get("target_staff_id") or 0) != staff["Doctor"]
                    or details.get("note") != "Synthetic API assignment"
                    or "reassigned" not in details
                    or details.get("reassigned") not in (False, 0)
                ):
                    raise SafeTestFailure("Assignment audit details did not match the synthetic request.")
                if audit["action"] == "FLAG_RESOLVED" and details.get("resolution_code") != "Device_Or_Data_Issue":
                    raise SafeTestFailure("Resolution audit did not record the valid resolution code.")
            now_counts = _baseline(cursor, patient_id)
            if now_counts["flags"] != baseline["flags"] + 1 or now_counts["flag_events"] != baseline["flag_events"] + 3 or now_counts["tasks"] != baseline["tasks"] or now_counts["escalations"] != baseline["escalations"]:
                raise SafeTestFailure("Patient-scoped lifecycle side-effect counts did not match the expected changes.")
    except SafeTestFailure as exc:
        test_error = str(exc)
    except Exception as exc:
        test_error = f"Unexpected {type(exc).__name__} during flag API lifecycle."

    cleanup_error: str | None = None
    if flag_id is not None:
        try:
            _cleanup(get_conn, verify_test_db_connection, flag_id=flag_id, patient_id=patient_id,
                     reason=reason, nurse_id=staff["Nurse"], doctor_id=staff["Doctor"])
        except SafeTestFailure as exc:
            cleanup_error = str(exc)
        except Exception as exc:
            cleanup_error = f"Cleanup failed with {type(exc).__name__}; no further cleanup was attempted."
    if cleanup_error:
        raise SafeTestFailure(f"{test_error or 'Flag API lifecycle check stopped.'} Cleanup stopped: {cleanup_error}")
    if test_error:
        raise SafeTestFailure(test_error)
    print("Synthetic flag acknowledgement API: PASS")
    print("Synthetic flag assignment API: PASS")
    print("Obsolete Phone_Resolved validation (HTTP 400, no state change): PASS")
    print("Valid resolution API and expected event/audit fields: PASS")
    print("No task/escalation side effects and exact synthetic cleanup: PASS")


if __name__ == "__main__":
    try:
        run()
    except SafeTestFailure as exc:
        print(f"Flag lifecycle API integration: FAILED - {exc}")
        sys.exit(1)
    except Exception as exc:
        print(f"Flag lifecycle API integration: FAILED - {type(exc).__name__}")
        sys.exit(1)
