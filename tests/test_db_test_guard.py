import os

import pytest

from backend.app import db, plan_service


TARGET = {
    "DB_HOST": "127.0.0.1",
    "DB_PORT": "3307",
    "DB_NAME": "careloop_repair_test",
}
FACTORIES = ("db", "plan_service")
INVALID_ENVIRONMENTS = (
    ("DB_HOST", None),
    ("DB_PORT", None),
    ("DB_NAME", None),
    ("DB_HOST", "localhost"),
    ("DB_PORT", "3306"),
    ("DB_NAME", "careloop"),
)


class FakeCursor:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, query):
        self.query = query


class FakeConnection:
    def cursor(self):
        return FakeCursor()

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def _set_process_target(monkeypatch, updates=None):
    updates = updates or {}
    for name, value in TARGET.items():
        monkeypatch.delenv(name, raising=False)
        selected = updates.get(name, value)
        if selected is not None:
            monkeypatch.setenv(name, selected)


def _set_plan_service_cache(monkeypatch, target=None):
    target = target or {
        "DB_HOST": os.getenv("DB_HOST", "localhost"),
        "DB_PORT": int(os.getenv("DB_PORT", "3306")),
        "DB_NAME": os.getenv("DB_NAME", "careloop"),
    }
    monkeypatch.setattr(plan_service, "DB_HOST", target["DB_HOST"])
    monkeypatch.setattr(plan_service, "DB_PORT", int(target["DB_PORT"]))
    monkeypatch.setattr(plan_service, "DB_NAME", target["DB_NAME"])


def _patch_constructor(monkeypatch, factory_name):
    module = db if factory_name == "db" else plan_service
    calls = []

    def fake_connect(**kwargs):
        # Capture only non-secret target fields for assertions.
        calls.append((kwargs["host"], str(kwargs["port"]), kwargs["database"]))
        return FakeConnection()

    monkeypatch.setattr(module.pymysql, "connect", fake_connect)
    return calls


def _open_connection(factory_name):
    if factory_name == "db":
        with db.get_conn():
            pass
    else:
        plan_service.get_db_connection()


@pytest.mark.parametrize("factory_name", FACTORIES)
@pytest.mark.parametrize("variable,bad_value", INVALID_ENVIRONMENTS)
def test_guard_rejects_invalid_process_target_before_connect(
    monkeypatch, factory_name, variable, bad_value
):
    updates = {variable: bad_value}
    _set_process_target(monkeypatch, updates)
    monkeypatch.setenv("CARELOOP_TEST_DB_GUARD", "1")
    # Keep cached settings on target to prove plan_service also checks the live
    # process environment, including when a required variable is missing.
    _set_plan_service_cache(monkeypatch, TARGET)
    calls = _patch_constructor(monkeypatch, factory_name)

    with pytest.raises(RuntimeError):
        _open_connection(factory_name)

    assert calls == []


@pytest.mark.parametrize("factory_name", FACTORIES)
def test_guard_accepts_exact_test_target(monkeypatch, factory_name):
    _set_process_target(monkeypatch)
    monkeypatch.setenv("CARELOOP_TEST_DB_GUARD", "1")
    _set_plan_service_cache(monkeypatch, TARGET)
    calls = _patch_constructor(monkeypatch, factory_name)

    _open_connection(factory_name)

    assert calls == [("127.0.0.1", "3307", "careloop_repair_test")]


def test_guard_checks_plan_service_cached_target(monkeypatch):
    _set_process_target(monkeypatch)
    monkeypatch.setenv("CARELOOP_TEST_DB_GUARD", "1")
    cached_target = dict(TARGET, DB_NAME="careloop")
    _set_plan_service_cache(monkeypatch, cached_target)
    calls = _patch_constructor(monkeypatch, "plan_service")

    with pytest.raises(RuntimeError):
        plan_service.get_db_connection()

    assert calls == []


@pytest.mark.parametrize("factory_name", FACTORIES)
def test_disabled_guard_preserves_connection_target(monkeypatch, factory_name):
    ordinary_target = {
        "DB_HOST": "localhost",
        "DB_PORT": "3306",
        "DB_NAME": "careloop",
    }
    _set_process_target(monkeypatch, ordinary_target)
    monkeypatch.delenv("CARELOOP_TEST_DB_GUARD", raising=False)
    _set_plan_service_cache(monkeypatch, ordinary_target)
    calls = _patch_constructor(monkeypatch, factory_name)

    _open_connection(factory_name)

    assert calls == [("localhost", "3306", "careloop")]


def test_unrecognized_guard_value_fails_closed(monkeypatch):
    _set_process_target(monkeypatch)
    monkeypatch.setenv("CARELOOP_TEST_DB_GUARD", "true")
    _set_plan_service_cache(monkeypatch, TARGET)
    calls = _patch_constructor(monkeypatch, "db")

    with pytest.raises(RuntimeError):
        _open_connection("db")

    assert calls == []
