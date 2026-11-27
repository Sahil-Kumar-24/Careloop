"""Mocked tests for the fail-closed DB guard; no real connection is opened."""

import os
import unittest
from unittest.mock import patch


# Disable dotenv before importing modules that read or cache configuration.
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["CARELOOP_TEST_DB_GUARD"] = "1"
os.environ["DB_HOST"] = "127.0.0.1"
os.environ["DB_PORT"] = "3307"
os.environ["DB_NAME"] = "careloop_repair_test"
os.environ["DB_USER"] = "mocked-test-account"
os.environ["DB_PASSWORD"] = "mocked-only-value"

from backend.app import db as db_module  # noqa: E402
from backend.app import plan_service  # noqa: E402


FACTORIES = ("db.get_conn", "plan_service.get_db_connection")
EXPECTED_ENV = {
    "CARELOOP_TEST_DB_GUARD": "1",
    "DB_HOST": "127.0.0.1",
    "DB_PORT": "3307",
    "DB_NAME": "careloop_repair_test",
    "PYTHON_DOTENV_DISABLED": "1",
    "DB_USER": "mocked-test-account",
    "DB_PASSWORD": "mocked-only-value",
}
EXPECTED_IDENTITY = {
    "server_port": 3307,
    "bind_address": "127.0.0.1",
    "data_directory": "C:/Users/sahil/CareLoopMySQLTest/Data/",
    "database_name": "careloop_repair_test",
}


class FakeCursor:
    def __init__(self, identity):
        self.identity = identity
        self.queries = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, *_args):
        self.queries.append(query)

    def fetchone(self):
        return self.identity


class FakeConnection:
    def __init__(self, identity=None):
        self.identity = EXPECTED_IDENTITY.copy() if identity is None else identity
        self.cursors = []
        self.closed = False
        self.committed = False
        self.rolled_back = False

    def cursor(self):
        cursor = FakeCursor(self.identity)
        self.cursors.append(cursor)
        return cursor

    def close(self):
        self.closed = True

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class GuardedConnectionFactoryTests(unittest.TestCase):
    def setUp(self):
        self.old_plan_target = (
            plan_service.DB_HOST,
            plan_service.DB_PORT,
            plan_service.DB_NAME,
        )
        self.old_plan_credentials = (plan_service.DB_USER, plan_service.DB_PASSWORD)
        self.env_patch = patch.dict(os.environ, EXPECTED_ENV, clear=False)
        self.env_patch.start()
        plan_service.DB_HOST = "127.0.0.1"
        plan_service.DB_PORT = 3307
        plan_service.DB_NAME = "careloop_repair_test"

    def tearDown(self):
        self.env_patch.stop()
        (
            plan_service.DB_HOST,
            plan_service.DB_PORT,
            plan_service.DB_NAME,
        ) = self.old_plan_target
        plan_service.DB_USER, plan_service.DB_PASSWORD = self.old_plan_credentials

    @staticmethod
    def factory_module(factory_name):
        return db_module if factory_name == "db.get_conn" else plan_service

    @staticmethod
    def call_factory(factory_name):
        if factory_name == "db.get_conn":
            with db_module.get_conn() as connection:
                return connection
        return plan_service.get_db_connection()

    def mock_connect(self, factory_name, connection):
        module = self.factory_module(factory_name)
        return patch.object(module.pymysql, "connect", return_value=connection)

    def test_missing_or_wrong_process_target_fails_before_connect(self):
        cases = (
            ("DB_HOST", None),
            ("DB_HOST", "localhost"),
            ("DB_PORT", None),
            ("DB_PORT", "3306"),
            ("DB_NAME", None),
            ("DB_NAME", "careloop"),
        )
        for factory_name in FACTORIES:
            for key, value in cases:
                with self.subTest(factory=factory_name, key=key, value=value):
                    calls = []
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value
                    module = self.factory_module(factory_name)
                    with patch.object(
                        module.pymysql,
                        "connect",
                        side_effect=lambda **kwargs: calls.append(kwargs),
                    ):
                        with self.assertRaises(RuntimeError):
                            self.call_factory(factory_name)
                    self.assertEqual(calls, [])
                    os.environ[key] = EXPECTED_ENV[key]

    def test_cached_plan_service_target_mismatch_fails_before_connect(self):
        plan_service.DB_NAME = "careloop"
        calls = []
        with patch.object(
            plan_service.pymysql,
            "connect",
            side_effect=lambda **kwargs: calls.append(kwargs),
        ):
            with self.assertRaises(RuntimeError):
                plan_service.get_db_connection()
        self.assertEqual(calls, [])

    def test_guarded_connections_require_explicit_process_credentials(self):
        for factory_name in FACTORIES:
            for key in ("PYTHON_DOTENV_DISABLED", "DB_USER", "DB_PASSWORD"):
                with self.subTest(factory=factory_name, missing=key):
                    os.environ.pop(key, None)
                    calls = []
                    module = self.factory_module(factory_name)
                    with patch.object(
                        module.pymysql,
                        "connect",
                        side_effect=lambda **kwargs: calls.append(kwargs),
                    ):
                        with self.assertRaises(RuntimeError):
                            self.call_factory(factory_name)
                    self.assertEqual(calls, [])
                    os.environ[key] = EXPECTED_ENV[key]

    def test_cached_plan_service_credentials_must_match_process(self):
        plan_service.DB_PASSWORD = "stale-mocked-value"
        calls = []
        with patch.object(
            plan_service.pymysql,
            "connect",
            side_effect=lambda **kwargs: calls.append(kwargs),
        ):
            with self.assertRaises(RuntimeError):
                plan_service.get_db_connection()
        self.assertEqual(calls, [])

    def test_exact_target_verifies_live_identity_for_both_factories(self):
        for factory_name in FACTORIES:
            with self.subTest(factory=factory_name):
                connection = FakeConnection()
                with self.mock_connect(factory_name, connection):
                    result = self.call_factory(factory_name)
                self.assertIs(result, connection)
                self.assertTrue(
                    any(
                        "@@global.bind_address" in query
                        for cursor in connection.cursors
                        for query in cursor.queries
                    )
                )
                if factory_name == "plan_service.get_db_connection":
                    connection.close()
                self.assertTrue(connection.closed)

    def test_live_identity_mismatch_closes_connection(self):
        mismatches = (
            ("server_port", 3306),
            ("bind_address", "0.0.0.0"),
            ("database_name", "careloop"),
            ("data_directory", "C:/ProgramData/MySQL/Data"),
        )
        for factory_name in FACTORIES:
            for field, value in mismatches:
                with self.subTest(factory=factory_name, field=field):
                    identity = EXPECTED_IDENTITY.copy()
                    identity[field] = value
                    connection = FakeConnection(identity)
                    with self.mock_connect(factory_name, connection):
                        with self.assertRaises(RuntimeError):
                            self.call_factory(factory_name)
                    self.assertTrue(connection.closed)

    def test_disabled_guard_preserves_configured_connection_target(self):
        os.environ["CARELOOP_TEST_DB_GUARD"] = "0"
        for factory_name in FACTORIES:
            with self.subTest(factory=factory_name):
                os.environ["CARELOOP_TEST_DB_GUARD"] = "0"
                connection = FakeConnection()
                module = self.factory_module(factory_name)
                calls = []
                if factory_name == "db.get_conn":
                    os.environ.update(
                        DB_HOST="localhost", DB_PORT="3306", DB_NAME="careloop"
                    )
                else:
                    plan_service.DB_HOST = "localhost"
                    plan_service.DB_PORT = 3306
                    plan_service.DB_NAME = "careloop"

                def fake_connect(**kwargs):
                    calls.append(kwargs)
                    return connection

                with patch.object(module.pymysql, "connect", side_effect=fake_connect):
                    result = self.call_factory(factory_name)
                self.assertIs(result, connection)
                self.assertEqual(calls[0]["host"], "localhost")
                self.assertEqual(calls[0]["port"], 3306)
                self.assertEqual(calls[0]["database"], "careloop")
                self.assertFalse(
                    any(
                        "@@global.bind_address" in query
                        for cursor in connection.cursors
                        for query in cursor.queries
                    )
                )
                os.environ.update(
                    DB_HOST="127.0.0.1",
                    DB_PORT="3307",
                    DB_NAME="careloop_repair_test",
                )
                plan_service.DB_HOST = "127.0.0.1"
                plan_service.DB_PORT = 3307
                plan_service.DB_NAME = "careloop_repair_test"

    def test_unrecognized_guard_value_fails_before_connect(self):
        os.environ["CARELOOP_TEST_DB_GUARD"] = "true-ish"
        for factory_name in FACTORIES:
            with self.subTest(factory=factory_name):
                calls = []
                module = self.factory_module(factory_name)
                with patch.object(
                    module.pymysql,
                    "connect",
                    side_effect=lambda **kwargs: calls.append(kwargs),
                ):
                    with self.assertRaises(RuntimeError):
                        self.call_factory(factory_name)
                self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
