"""Limit the test application's grants to schema-scoped CRUD and procedures."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path


TARGET_DB = "careloop_repair_test"
EXPECTED_PRIVILEGES = {"SELECT", "INSERT", "UPDATE", "DELETE", "EXECUTE"}
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def account_literal(account: str) -> str:
    if "@" not in account:
        raise RuntimeError("MySQL returned an invalid application account identity")
    username, host = account.rsplit("@", 1)
    if not re.fullmatch(r"[A-Za-z0-9_$.-]+", username) or not re.fullmatch(
        r"[A-Za-z0-9_.:%-]+", host
    ):
        raise RuntimeError("Application account identity has unsupported characters")
    return f"'{username}'@'{host}'"


def grant_info(statements: list[str]) -> list[tuple[set[str], str]]:
    grants = []
    for statement in statements:
        match = re.match(r"^GRANT\s+(.+?)\s+ON\s+(.+?)\s+TO\s+", statement, re.I)
        if match:
            privileges = {item.strip().upper() for item in match.group(1).split(",")}
            scope = match.group(2).replace("`", "").lower()
            grants.append((privileges, scope))
    return grants


def _show_grants(cursor, account: str | None = None) -> list[str]:
    if account is None:
        cursor.execute("SHOW GRANTS FOR CURRENT_USER()")
    else:
        cursor.execute(f"SHOW GRANTS FOR {account}")
    return [str(next(iter(row.values()))) for row in cursor.fetchall()]


def _has_grant_option(statements: list[str]) -> bool:
    return any("WITH GRANT OPTION" in statement.upper() for statement in statements)


def _is_exact_test_scope(grants: list[tuple[set[str], str]]) -> bool:
    if not grants:
        return True
    for privileges, scope in grants:
        if scope == "*.*" and privileges == {"USAGE"}:
            continue
        if scope != f"{TARGET_DB}.*" or privileges not in (
            {"ALL PRIVILEGES"}, EXPECTED_PRIVILEGES
        ):
            return False
    return True


def _is_desired(grants: list[tuple[set[str], str]]) -> bool:
    target = [(privileges, scope) for privileges, scope in grants if scope == f"{TARGET_DB}.*"]
    return target == [(EXPECTED_PRIVILEGES, f"{TARGET_DB}.*")]


def apply() -> bool:
    required_environment = {
        "CARELOOP_TEST_DB_GUARD": "1",
        "DB_HOST": "127.0.0.1",
        "DB_PORT": "3307",
        "DB_NAME": TARGET_DB,
        "PYTHON_DOTENV_DISABLED": "1",
    }
    if any(os.environ.get(key) != value for key, value in required_environment.items()):
        raise RuntimeError("Exact guarded test database process environment is required")
    app_user = os.environ.get("CARELOOP_APP_DB_USER")
    app_password = os.environ.get("CARELOOP_APP_DB_PASSWORD")
    admin_user = os.environ.get("DB_USER")
    admin_password = os.environ.get("DB_PASSWORD")
    if not app_user or not app_password or not admin_user or not admin_password:
        raise RuntimeError("Protected app and admin credentials must be supplied by the launcher")

    from backend.app.db import get_conn
    from backend.app.db_guard import verify_test_db_connection

    # Resolve the app account through a separately guarded app connection.
    os.environ["DB_USER"] = app_user
    os.environ["DB_PASSWORD"] = app_password
    try:
        with get_conn() as app_connection, app_connection.cursor() as app_cursor:
            app_cursor.execute("SELECT CURRENT_USER() AS account_name")
            app_account = app_cursor.fetchone()["account_name"]
            app_grants = _show_grants(app_cursor)
    finally:
        os.environ["DB_USER"] = admin_user
        os.environ["DB_PASSWORD"] = admin_password

    app_account_sql = account_literal(app_account)
    app_grants_parsed = grant_info(app_grants)
    if app_account.split("@", 1)[0].lower() == "root":
        raise RuntimeError("The application credential resolves to root; refusing to change its grants")
    if not _is_exact_test_scope(app_grants_parsed):
        raise RuntimeError("The application account has grants outside the test schema; no grants were changed")

    with get_conn() as admin_connection, admin_connection.cursor() as admin_cursor:
        admin_cursor.execute("SELECT CURRENT_USER() AS account_name, DATABASE() AS database_name")
        admin_identity = admin_cursor.fetchone()
        if admin_identity["database_name"] != TARGET_DB:
            raise RuntimeError("Selected database is not the isolated test database")
        admin_account = admin_identity["account_name"]
        if admin_account == app_account:
            raise RuntimeError("Admin and app credentials resolve to the same account; refusing")
        admin_grants = _show_grants(admin_cursor)
        if not _has_grant_option(admin_grants):
            raise RuntimeError("Test admin account lacks GRANT OPTION; no grants were changed")

        app_has_grant_option = any("WITH GRANT OPTION" in grant.upper() for grant in app_grants)
        if _is_desired(app_grants_parsed) and not app_has_grant_option:
            return False

        verify_test_db_connection(admin_connection)
        if any(scope == f"{TARGET_DB}.*" and privileges == {"ALL PRIVILEGES"}
               for privileges, scope in app_grants_parsed):
            admin_cursor.execute(
                f"REVOKE ALL PRIVILEGES ON `{TARGET_DB}`.* FROM {app_account_sql}"
            )

        verify_test_db_connection(admin_connection)
        privilege_sql = ", ".join(sorted(EXPECTED_PRIVILEGES))
        admin_cursor.execute(
            f"GRANT {privilege_sql} ON `{TARGET_DB}`.* TO {app_account_sql}"
        )

        granted = grant_info(_show_grants(admin_cursor, app_account_sql))
        app_final_grants = _show_grants(admin_cursor, app_account_sql)
        if not _is_desired(granted) or any(
            "WITH GRANT OPTION" in grant.upper() for grant in app_final_grants
        ):
            raise RuntimeError("Application grants did not match the least-privilege target")
    return True


if __name__ == "__main__":
    try:
        changed = apply()
    except RuntimeError as exc:
        print(f"Test app privilege setup blocked: {exc}")
        sys.exit(1)
    except Exception as exc:
        code = exc.args[0] if getattr(exc, "args", None) and isinstance(exc.args[0], int) else None
        print(f"Test app privilege setup failed: {type(exc).__name__}; MySQL error code: {code}")
        sys.exit(1)
    print("Test application privileges are scoped to SELECT, INSERT, UPDATE, DELETE, and EXECUTE on careloop_repair_test.*.")
