"""Apply only the approved additive raw telemetry table migration to test DB."""

from __future__ import annotations

import re
import os
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MIGRATION = PROJECT_ROOT / "database" / "migrations" / "test_only" / "2026-11-22-raw-sensor-readings.sql"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def approved_create_statement() -> str:
    source = MIGRATION.read_text(encoding="utf-8")
    without_comments = re.sub(r"(?m)^\s*--.*$", "", source).strip()
    statements = [part.strip() for part in without_comments.split(";") if part.strip()]
    if len(statements) != 2 or statements[0] != "USE `careloop_repair_test`":
        raise RuntimeError("Migration content does not match the narrowly approved test-only shape")
    create_sql = statements[1]
    if not create_sql.startswith("CREATE TABLE IF NOT EXISTS `raw_sensor_readings` ("):
        raise RuntimeError("Migration does not contain the approved raw table creation")
    if re.match(r"\s*(DROP|ALTER|TRUNCATE|INSERT|UPDATE|DELETE|REPLACE|CALL)\b", create_sql, re.I):
        raise RuntimeError("Migration contains a non-additive or data-changing operation")
    return create_sql


def _fetchone(cursor, query: str, params=()):
    cursor.execute(query, params)
    return cursor.fetchone()


def _preflight_devices(cursor) -> None:
    table = _fetchone(
        cursor,
        """SELECT ENGINE, TABLE_COLLATION FROM information_schema.TABLES
           WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'devices'""",
    )
    if not table or table["ENGINE"] != "InnoDB" or table["TABLE_COLLATION"] != "utf8mb4_0900_ai_ci":
        raise RuntimeError("devices engine or collation is not compatible with the approved migration")

    cursor.execute(
        """SELECT COLUMN_NAME, DATA_TYPE, COLUMN_TYPE, CHARACTER_MAXIMUM_LENGTH,
                  IS_NULLABLE, CHARACTER_SET_NAME, COLLATION_NAME
           FROM information_schema.COLUMNS
           WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'devices'
             AND COLUMN_NAME IN ('device_id', 'patient_id')"""
    )
    columns = {row["COLUMN_NAME"]: row for row in cursor.fetchall()}
    device_id = columns.get("device_id")
    patient_id = columns.get("patient_id")
    if (
        not device_id
        or device_id["DATA_TYPE"] != "varchar"
        or int(device_id["CHARACTER_MAXIMUM_LENGTH"] or 0) != 60
        or device_id["IS_NULLABLE"] != "NO"
        or device_id["CHARACTER_SET_NAME"] != "utf8mb4"
        or device_id["COLLATION_NAME"] != "utf8mb4_0900_ai_ci"
        or not patient_id
        or patient_id["COLUMN_TYPE"] != "int"
        or patient_id["IS_NULLABLE"] != "NO"
    ):
        raise RuntimeError("devices.device_id/patient_id columns do not match the migration foreign key")

    cursor.execute(
        """SELECT INDEX_NAME, SEQ_IN_INDEX, COLUMN_NAME
           FROM information_schema.STATISTICS
           WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'devices' AND NON_UNIQUE = 0
           ORDER BY INDEX_NAME, SEQ_IN_INDEX"""
    )
    indexes: dict[str, list[str]] = {}
    for row in cursor.fetchall():
        indexes.setdefault(row["INDEX_NAME"], []).append(row["COLUMN_NAME"])
    if not any(columns == ["device_id", "patient_id"] for columns in indexes.values()):
        raise RuntimeError("devices lacks the exact unique (device_id, patient_id) key")


def _has_create_privilege(cursor) -> bool:
    cursor.execute("SHOW GRANTS FOR CURRENT_USER()")
    for row in cursor.fetchall():
        statement = str(next(iter(row.values())))
        grant = re.match(r"^\s*GRANT\s+(.+?)\s+ON\s+(.+?)\s+TO\s+", statement, re.I)
        if not grant:
            continue
        privileges = {item.strip().upper() for item in grant.group(1).split(",")}
        scope = grant.group(2).replace("`", "").lower()
        if scope not in {"*.*", "careloop_repair_test.*"}:
            continue
        if "CREATE" in privileges or "ALL PRIVILEGES" in privileges:
            return True
    return False


def apply() -> bool:
    create_sql = approved_create_statement()
    required_environment = {
        "CARELOOP_TEST_DB_GUARD": "1",
        "DB_HOST": "127.0.0.1",
        "DB_PORT": "3307",
        "DB_NAME": "careloop_repair_test",
        "PYTHON_DOTENV_DISABLED": "1",
    }
    if any(os.environ.get(key) != value for key, value in required_environment.items()):
        raise RuntimeError("Exact guarded test database process environment is required")
    from backend.app.db import get_conn
    from backend.app.db_guard import verify_test_db_connection

    with get_conn() as connection, connection.cursor() as cursor:
        if _fetchone(cursor, "SELECT DATABASE() AS db_name")["db_name"] != "careloop_repair_test":
            raise RuntimeError("Selected database is not the isolated test database")
        if not _has_create_privilege(cursor):
            raise RuntimeError("Migration credential lacks CREATE privilege; no DDL was executed")
        existing = _fetchone(
            cursor,
            """SELECT TABLE_NAME FROM information_schema.TABLES
               WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'raw_sensor_readings'""",
        )
        if existing:
            raise RuntimeError("raw_sensor_readings already exists; no DDL was executed")

        _preflight_devices(cursor)
        verify_test_db_connection(connection)
        cursor.execute(create_sql)

        created = _fetchone(
            cursor,
            """SELECT ENGINE, TABLE_COLLATION FROM information_schema.TABLES
               WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'raw_sensor_readings'""",
        )
        if not created or created["ENGINE"] != "InnoDB" or created["TABLE_COLLATION"] != "utf8mb4_0900_ai_ci":
            raise RuntimeError("Created raw_sensor_readings table did not match expected metadata")
    return True


if __name__ == "__main__":
    try:
        apply()
    except RuntimeError as exc:
        print(f"Guarded raw sensor migration blocked: {exc}")
        sys.exit(1)
    except Exception as exc:
        code = exc.args[0] if getattr(exc, "args", None) and isinstance(exc.args[0], int) else None
        if code is None:
            print(f"Guarded raw sensor migration failed: {type(exc).__name__}")
        else:
            print(f"Guarded raw sensor migration failed: {type(exc).__name__}; MySQL error code: {code}")
        sys.exit(1)
    print("The additive raw sensor table migration was applied and verified in the guarded test database.")
