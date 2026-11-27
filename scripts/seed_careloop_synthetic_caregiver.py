"""Add the reserved consented synthetic caregiver login to the demo patient."""

from __future__ import annotations

import json
import os
import sys

import bcrypt


PATIENT_CODE = "CL-DEMO-001"
CAREGIVER_EMAIL = "demo.caregiver@careloop.invalid"
CAREGIVER_NAME = "DEMO CAREGIVER - SYNTHETIC"
PLACEHOLDER_PHONE = "0000000000"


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


def _password_hash() -> str:
    password = os.environ.get("CARELOOP_DEMO_CAREGIVER_PASSWORD")
    if not password or len(password.encode("utf-8")) > 72:
        raise RuntimeError("Protected synthetic caregiver password is missing or invalid")
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def seed() -> dict[str, int | str]:
    _assert_exact_process_target()
    password_hash = _password_hash()
    from backend.app.db import get_conn
    from backend.app.db_guard import verify_test_db_connection

    with get_conn() as connection, connection.cursor() as cursor:
        verify_test_db_connection(connection)
        cursor.execute("SELECT patient_id FROM patients WHERE patient_code=%s", (PATIENT_CODE,))
        patients = cursor.fetchall()
        if len(patients) != 1:
            raise RuntimeError("Reserved synthetic patient is missing or ambiguous")
        patient_id = int(patients[0]["patient_id"])

        cursor.execute(
            "SELECT caregiver_id, patient_id, full_name, phone, consent_granted, is_primary FROM caregivers WHERE patient_id=%s AND full_name=%s",
            (patient_id, CAREGIVER_NAME),
        )
        caregivers = cursor.fetchall()
        cursor.execute(
            "SELECT account_id, account_role, patient_id, caregiver_id, staff_id, password_hash FROM user_accounts WHERE email=%s",
            (CAREGIVER_EMAIL,),
        )
        accounts = cursor.fetchall()
        if caregivers or accounts:
            if len(caregivers) != 1 or len(accounts) != 1:
                raise RuntimeError("A reserved synthetic caregiver identifier is partially occupied")
            caregiver = caregivers[0]
            account = accounts[0]
            if (
                int(caregiver["patient_id"]) != patient_id
                or caregiver["full_name"] != CAREGIVER_NAME
                or caregiver["phone"] != PLACEHOLDER_PHONE
                or int(caregiver["consent_granted"]) != 1
                or int(caregiver["is_primary"]) != 1
                or account["account_role"] != "Caregiver"
                or account["patient_id"] is not None
                or int(account["caregiver_id"] or 0) != int(caregiver["caregiver_id"])
                or account["staff_id"] is not None
                or not bcrypt.checkpw(
                    os.environ["CARELOOP_DEMO_CAREGIVER_PASSWORD"].encode("utf-8"),
                    account["password_hash"].encode("ascii"),
                )
            ):
                raise RuntimeError("Reserved synthetic caregiver metadata does not match")
            return {"caregiver_id": int(caregiver["caregiver_id"]), "patient_id": patient_id, "status": "already_seeded"}

        verify_test_db_connection(connection)
        cursor.execute(
            """INSERT INTO caregivers
               (patient_id,full_name,phone,relationship,consent_granted,is_primary)
               VALUES (%s,%s,%s,'Family Helper',1,1)""",
            (patient_id, CAREGIVER_NAME, PLACEHOLDER_PHONE),
        )
        caregiver_id = int(cursor.lastrowid)

        verify_test_db_connection(connection)
        cursor.execute(
            """INSERT INTO user_accounts
               (email,password_hash,account_role,patient_id,caregiver_id,staff_id)
               VALUES (%s,%s,'Caregiver',NULL,%s,NULL)""",
            (CAREGIVER_EMAIL, password_hash, caregiver_id),
        )

    return {"caregiver_id": caregiver_id, "patient_id": patient_id, "status": "seeded"}


if __name__ == "__main__":
    try:
        print(json.dumps(seed()))
    except RuntimeError as exc:
        print(f"Synthetic caregiver setup blocked: {exc}")
        sys.exit(1)
    except Exception as exc:
        code = exc.args[0] if getattr(exc, "args", None) and isinstance(exc.args[0], int) else None
        print(f"Synthetic caregiver setup failed: {type(exc).__name__}; MySQL error code: {code}")
        sys.exit(1)
