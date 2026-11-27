"""
app/db.py — CareLoop Database Helper

Raw SQL access via PyMySQL (no ORM).
Enforces session time_zone = '+05:30' (IST) and DictCursor.
Provides transactional commit/rollback via contextmanager.
"""

import os
from contextlib import contextmanager
import pymysql
import pymysql.cursors
from dotenv import load_dotenv
from .db_guard import (
    validate_test_db_credentials,
    validate_test_db_target,
    verify_test_db_connection,
)

load_dotenv()


@contextmanager
def get_conn():
    host = os.getenv("DB_HOST", "localhost")
    port = int(os.getenv("DB_PORT", "3306"))
    database = os.getenv("DB_NAME", "careloop")
    validate_test_db_target(host, port, database)
    user = os.getenv("DB_USER", "careloop_api")
    password = os.getenv("DB_PASSWORD", "careloop_dev_pass")
    validate_test_db_credentials(user, password)
    conn = pymysql.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        database=database,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )
    try:
        verify_test_db_connection(conn)
    except Exception:
        conn.close()
        raise
    try:
        with conn.cursor() as cur:
            cur.execute("SET time_zone = '+05:30'")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
