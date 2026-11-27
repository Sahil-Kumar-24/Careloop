"""Create only the reserved synthetic patient, staff and login accounts."""

from __future__ import annotations

import bcrypt
import json
import os
import sys


PATIENT_CODE = "CL-DEMO-001"
PATIENT_EMAIL = "demo.patient@careloop.invalid"
DOCTOR_EMAIL = "demo.doctor@careloop.invalid"
NURSE_EMAIL = "demo.nurse@careloop.invalid"


def _assert_exact_process_target() -> None:
    expected = {
        "CARELOOP_TEST_DB_GUARD": "1",
        "DB_HOST": "127.0.0.1",
        "DB_PORT": "3307",
        "DB_NAME": "careloop_repair_test",
        "PYTHON_DOTENV_DISABLED": "1",
    }
    if any(os.environ.get(key) != value for key, value in expected.items()):
        raise RuntimeError("Exact guarded test database environment is required")


def _password_hash(environment_name: str) -> str:
    password = os.environ.get(environment_name)
    if not password or len(password.encode("utf-8")) > 72:
        raise RuntimeError("Protected synthetic login password is missing or invalid")
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def seed() -> dict[str, int | str]:
    _assert_exact_process_target()
    hashes = {
        PATIENT_EMAIL: _password_hash("CARELOOP_DEMO_PATIENT_PASSWORD"),
        DOCTOR_EMAIL: _password_hash("CARELOOP_DEMO_DOCTOR_PASSWORD"),
        NURSE_EMAIL: _password_hash("CARELOOP_DEMO_NURSE_PASSWORD"),
    }
    from backend.app.db import get_conn
    from backend.app.db_guard import verify_test_db_connection

    with get_conn() as connection, connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE() AS database_name")
        if cursor.fetchone()["database_name"] != "careloop_repair_test":
            raise RuntimeError("Selected database is not the isolated test database")

        cursor.execute(
            """SELECT patient_id FROM patients WHERE patient_code = %s""",
            (PATIENT_CODE,),
        )
        patient_rows = cursor.fetchall()
        cursor.execute(
            """SELECT account_id,email,account_role,patient_id,staff_id,password_hash
               FROM user_accounts WHERE email IN (%s,%s,%s) ORDER BY email""",
            (PATIENT_EMAIL, DOCTOR_EMAIL, NURSE_EMAIL),
        )
        account_rows = cursor.fetchall()
        cursor.execute(
            """SELECT staff_id,staff_role,email FROM care_staff
               WHERE email IN (%s,%s) ORDER BY email""",
            (DOCTOR_EMAIL, NURSE_EMAIL),
        )
        staff_rows = cursor.fetchall()

        if patient_rows or account_rows or staff_rows:
            if len(patient_rows) != 1 or len(account_rows) != 3 or len(staff_rows) != 2:
                raise RuntimeError("A reserved synthetic identifier is occupied; no records were changed")
            patient_id = int(patient_rows[0]["patient_id"])
            accounts = {row["email"]: row for row in account_rows}
            staff = {row["email"]: row for row in staff_rows}
            expected_roles = {
                PATIENT_EMAIL: ("Patient", patient_id, None),
                DOCTOR_EMAIL: ("Doctor", None, int(staff[DOCTOR_EMAIL]["staff_id"])),
                NURSE_EMAIL: ("Nurse", None, int(staff[NURSE_EMAIL]["staff_id"])),
            }
            for email, (role, expected_patient, expected_staff) in expected_roles.items():
                row = accounts.get(email)
                if not row or row["account_role"] != role:
                    raise RuntimeError("Reserved demo account metadata does not match; no records were changed")
                if row["patient_id"] != expected_patient or row["staff_id"] != expected_staff:
                    raise RuntimeError("Reserved demo account ownership does not match; no records were changed")
                if not bcrypt.checkpw(
                    os.environ[
                        {
                            PATIENT_EMAIL: "CARELOOP_DEMO_PATIENT_PASSWORD",
                            DOCTOR_EMAIL: "CARELOOP_DEMO_DOCTOR_PASSWORD",
                            NURSE_EMAIL: "CARELOOP_DEMO_NURSE_PASSWORD",
                        }[email]
                    ].encode("utf-8"),
                    row["password_hash"].encode("ascii"),
                ):
                    raise RuntimeError("Protected demo credential does not match existing synthetic account")
            return {
                "patient_id": patient_id,
                "doctor_staff_id": int(staff[DOCTOR_EMAIL]["staff_id"]),
                "nurse_staff_id": int(staff[NURSE_EMAIL]["staff_id"]),
                "status": "already_seeded",
            }

        verify_test_db_connection(connection)
        cursor.execute(
            """INSERT INTO patients (full_name,patient_code,preferred_language,consent_status)
               VALUES (%s,%s,'en','Pending')""",
            ("DEMO PATIENT - SYNTHETIC", PATIENT_CODE),
        )
        patient_id = int(cursor.lastrowid)

        verify_test_db_connection(connection)
        cursor.execute(
            """INSERT INTO care_staff (full_name,staff_role,specialization,email)
               VALUES (%s,'Doctor',%s,%s)""",
            ("DEMO DOCTOR - SYNTHETIC", "Prototype demonstration", DOCTOR_EMAIL),
        )
        doctor_id = int(cursor.lastrowid)

        verify_test_db_connection(connection)
        cursor.execute(
            """INSERT INTO care_staff (full_name,staff_role,specialization,email)
               VALUES (%s,'Nurse',%s,%s)""",
            ("DEMO NURSE - SYNTHETIC", "Prototype demonstration", NURSE_EMAIL),
        )
        nurse_id = int(cursor.lastrowid)

        verify_test_db_connection(connection)
        cursor.execute(
            """INSERT INTO care_assignments (patient_id,staff_id,assignment_role)
               VALUES (%s,%s,'Primary_Doctor')""",
            (patient_id, doctor_id),
        )

        verify_test_db_connection(connection)
        cursor.execute(
            """INSERT INTO care_assignments (patient_id,staff_id,assignment_role)
               VALUES (%s,%s,'Nurse')""",
            (patient_id, nurse_id),
        )

        for email, role, password_hash, patient_ref, staff_ref in (
            (PATIENT_EMAIL, "Patient", hashes[PATIENT_EMAIL], patient_id, None),
            (DOCTOR_EMAIL, "Doctor", hashes[DOCTOR_EMAIL], None, doctor_id),
            (NURSE_EMAIL, "Nurse", hashes[NURSE_EMAIL], None, nurse_id),
        ):
            verify_test_db_connection(connection)
            cursor.execute(
                """INSERT INTO user_accounts
                   (email,password_hash,account_role,patient_id,caregiver_id,staff_id)
                   VALUES (%s,%s,%s,%s,NULL,%s)""",
                (email, password_hash, role, patient_ref, staff_ref),
            )

    return {
        "patient_id": patient_id,
        "doctor_staff_id": doctor_id,
        "nurse_staff_id": nurse_id,
        "status": "seeded",
    }


if __name__ == "__main__":
    try:
        result = seed()
    except RuntimeError as exc:
        print(f"Synthetic account setup blocked: {exc}")
        sys.exit(1)
    except Exception as exc:
        code = exc.args[0] if getattr(exc, "args", None) and isinstance(exc.args[0], int) else None
        print(f"Synthetic account setup failed: {type(exc).__name__}; MySQL error code: {code}")
        sys.exit(1)
    print(json.dumps(result))
