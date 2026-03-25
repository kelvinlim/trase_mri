"""SQLite connection helper for FastAPI."""

import os
import sqlite3
from contextlib import contextmanager

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT_DIR, "db", "trase_mri.db")

DB_PATH = os.environ.get("TRASE_MRI_DB", DEFAULT_DB)


def get_connection():
    """Return a sqlite3 connection with row_factory set."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def get_db():
    """FastAPI dependency that yields a connection and closes it after."""
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()
