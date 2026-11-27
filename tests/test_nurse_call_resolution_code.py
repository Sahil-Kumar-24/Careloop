from pathlib import Path

import pymysql
import pytest
from fastapi import HTTPException

from backend.app import main


class FakeCursor:
    def __init__(self, procedure_error=None):
        self.procedure_error = procedure_error
        self.procedure_calls = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, query, params=None):
        self.query = query

    def fetchone(self):
        return {"flag_id": 42, "severity": "Review_Soon", "status": "Open"}

    def callproc(self, name, args):
        self.procedure_calls.append((name, args))
        if self.procedure_error:
            raise self.procedure_error


class FakeConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def cursor(self):
        return self.fake_cursor


def call_resolve(monkeypatch, body, procedure_error=None):
    cursor = FakeCursor(procedure_error)
    monkeypatch.setattr(main, "get_conn", lambda: FakeConnection(cursor))
    response = main.resolve_flag(42, body, {"staff_id": 7, "role": "Nurse"})
    return response, cursor


def test_nurse_call_uses_existing_patient_contacted_code():
    root = Path(__file__).resolve().parents[1]
    api_source = (root / "frontend/src/services/api.js").read_text(encoding="utf-8")
    nurse_call_source = (root / "frontend/src/components/NurseCallListView.jsx").read_text(encoding="utf-8")

    assert "resolutionCode = 'Patient_Contacted'" in api_source
    assert "resolveRoutineFlag(resolvePromptFlag.flag_id, 'Patient_Contacted', resolveNote.trim())" in nurse_call_source
    assert "Phone_Resolved" not in api_source + nurse_call_source


def test_resolve_route_accepts_patient_contacted_and_preserves_note(monkeypatch):
    body = main.ResolveIn(
        resolution_code="Patient_Contacted",
        resolution_note="Called patient and reviewed guidance.",
    )

    response, cursor = call_resolve(monkeypatch, body)

    assert response == {"status": "resolved", "flag_id": 42, "staff_id": 7}
    assert cursor.procedure_calls == [
        ("sp_resolve_flag", (42, 7, "Patient_Contacted", "Called patient and reviewed guidance.", False))
    ]


def test_resolve_route_rejects_invalid_code_with_http_400(monkeypatch):
    body = main.ResolveIn(resolution_code="Phone_Resolved", resolution_note="Phone resolution note.")
    cursor = FakeCursor()
    monkeypatch.setattr(main, "get_conn", lambda: FakeConnection(cursor))

    with pytest.raises(HTTPException) as error:
        main.resolve_flag(42, body, {"staff_id": 7, "role": "Nurse"})

    assert error.value.status_code == 400
    assert error.value.detail == "Invalid resolution code"
    assert cursor.procedure_calls == []


def test_invalid_resolution_code_signal_maps_to_http_400(monkeypatch):
    body = main.ResolveIn(resolution_code="Patient_Contacted", resolution_note="Phone resolution note.")
    procedure_error = pymysql.err.OperationalError(1644, "Invalid resolution code")

    with pytest.raises(HTTPException) as error:
        call_resolve(monkeypatch, body, procedure_error)

    assert error.value.status_code == 400
    assert error.value.detail == "Invalid resolution code"


def test_dismissal_default_and_boolean_semantics_are_preserved(monkeypatch):
    cursor = FakeCursor()
    monkeypatch.setattr(main, "get_conn", lambda: FakeConnection(cursor))

    response = main.dismiss_flag(42, main.DismissIn(), {"staff_id": 7, "role": "Nurse"})

    assert response == {"status": "dismissed", "flag_id": 42, "staff_id": 7}
    assert cursor.procedure_calls == [
        ("sp_resolve_flag", (42, 7, "False_Alarm", "", True))
    ]
