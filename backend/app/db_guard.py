"""Fail-closed database target validation for isolated test runs."""

import os


_GUARD_ENV = "CARELOOP_TEST_DB_GUARD"
_EXPECTED_TARGET = {
    "DB_HOST": "127.0.0.1",
    "DB_PORT": "3307",
    "DB_NAME": "careloop_repair_test",
}
_EXPECTED_DATA_DIRECTORY = os.path.normcase(
    os.path.normpath(r"C:\Users\sahil\CareLoopMySQLTest\Data")
)
_DISABLED_VALUES = {"0", "false", "no", "off"}


def test_db_guard_enabled():
    """Return whether the explicit isolated-test guard is active."""
    value = os.environ.get(_GUARD_ENV)
    if value is None or value.strip().lower() in _DISABLED_VALUES:
        return False
    if value != "1":
        raise RuntimeError(f"{_GUARD_ENV} must be set to 1 or explicitly disabled")
    return True


def validate_test_db_target(host, port, database):
    """Reject any connection target other than the isolated test DB when enabled."""
    if not test_db_guard_enabled():
        return

    if any(os.environ.get(key) != value for key, value in _EXPECTED_TARGET.items()):
        raise RuntimeError(
            "Test database guard requires DB_HOST=127.0.0.1, DB_PORT=3307, "
            "and DB_NAME=careloop_repair_test"
        )

    effective_target = (host, str(port), database)
    expected_target = (
        _EXPECTED_TARGET["DB_HOST"],
        _EXPECTED_TARGET["DB_PORT"],
        _EXPECTED_TARGET["DB_NAME"],
    )
    if effective_target != expected_target:
        raise RuntimeError(
            "Cached database connection settings do not match the guarded test database"
        )


def validate_test_db_credentials(user, password):
    """Require explicit process credentials and disabled dotenv in guarded runs."""
    if not test_db_guard_enabled():
        return
    if os.environ.get("PYTHON_DOTENV_DISABLED") != "1":
        raise RuntimeError("Guarded test runs require PYTHON_DOTENV_DISABLED=1")
    process_user = os.environ.get("DB_USER")
    process_password = os.environ.get("DB_PASSWORD")
    if (
        not process_user
        or not process_password
        or user != process_user
        or password != process_password
    ):
        raise RuntimeError("Guarded test runs require explicit process-level database credentials")


def verify_test_db_connection(connection):
    """Verify the live server identity before guarded application queries run."""
    if not test_db_guard_enabled():
        return

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """SELECT @@port AS server_port,
                          @@global.bind_address AS bind_address,
                          @@datadir AS data_directory,
                          DATABASE() AS database_name"""
            )
            row = cursor.fetchone()
    except Exception:
        raise RuntimeError("Unable to verify the connected test database identity") from None

    if isinstance(row, dict):
        server_port = row.get("server_port")
        bind_address = row.get("bind_address")
        data_directory = row.get("data_directory")
        database_name = row.get("database_name")
    else:
        try:
            server_port, bind_address, data_directory, database_name = row
        except (TypeError, ValueError):
            raise RuntimeError("Connected database returned invalid identity metadata") from None

    actual_data_directory = os.path.normcase(
        os.path.normpath(str(data_directory).replace("/", os.sep))
    )
    if (
        int(server_port) != int(_EXPECTED_TARGET["DB_PORT"])
        or bind_address != "127.0.0.1"
        or actual_data_directory != _EXPECTED_DATA_DIRECTORY
        or database_name != _EXPECTED_TARGET["DB_NAME"]
    ):
        raise RuntimeError("Connected MySQL server is not the isolated CareLoop test instance")
