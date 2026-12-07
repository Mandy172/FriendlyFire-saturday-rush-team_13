"""SQLite connections. The path is read from the db package (db.DB_PATH) on every connect, so tests and config can point it elsewhere."""
from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from typing import Iterator

import config

DB_PATH = config.DB_PATH  # PAWNA_DB_PATH overrides it; tests point it at a temp file



BUSY_TIMEOUT_SECONDS = 5  # how long a writer waits for another writer's transaction before giving up



def _now():
    return datetime.now().isoformat(timespec="seconds")



def connect() -> sqlite3.Connection:
    """Autocommit connection (each statement commits on its own); use transaction() for multi-step writes."""
    import db  # the package: db.DB_PATH can be changed at runtime (tests, scripts/seed_demo.py)

    conn = sqlite3.connect(db.DB_PATH, timeout=db.BUSY_TIMEOUT_SECONDS, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn



@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE: takes the write lock up front, so two writers cannot both read-then-write the same data.
    A second writer waits up to BUSY_TIMEOUT_SECONDS, then sees the first writer's committed result."""
    with closing(connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        else:
            conn.execute("COMMIT")
