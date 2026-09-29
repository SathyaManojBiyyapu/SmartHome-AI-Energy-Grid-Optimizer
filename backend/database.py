"""SQLite database layer for the Smart-Home AI Energy Grid Optimizer.

Stores smart-meter readings produced by the simulator. These rows feed both
the history API and the scikit-learn forecast model.
"""

import os
import sqlite3
from contextlib import contextmanager

# The database file lives next to this module (backend/energy.db).
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "energy.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,       -- ISO 8601 local time, e.g. 2026-09-01T14:05:00
    power_kw REAL NOT NULL,        -- total home consumption
    solar_kw REAL NOT NULL,        -- solar generation
    battery_pct REAL NOT NULL,     -- battery state of charge (0-100)
    battery_flow_kw REAL NOT NULL, -- + charging, - discharging
    grid_kw REAL NOT NULL          -- + importing, - exporting
);
CREATE INDEX IF NOT EXISTS idx_readings_timestamp ON readings(timestamp);
"""

STAB_SCHEMA = """
CREATE TABLE IF NOT EXISTS stabilizer_readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    voltage_v REAL NOT NULL,
    current_a REAL NOT NULL,
    frequency_hz REAL NOT NULL,
    load_pct REAL NOT NULL,
    status TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_stab_timestamp ON stabilizer_readings(timestamp);
"""


@contextmanager
def get_db():
    """Context manager yielding an open sqlite3 connection.

    Commits automatically on clean exit and always closes the connection.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """Create the schema if it does not exist yet."""
    with get_db() as conn:
        conn.executescript(SCHEMA)
        conn.executescript(STAB_SCHEMA)
    # Capstone collections (homes, appliances, readings, AI tables...)
    import store  # local import avoids a circular import at module load
    store.init_store()


def insert_reading(
    ts: str,
    power_kw: float,
    solar_kw: float,
    battery_pct: float,
    battery_flow_kw: float,
    grid_kw: float,
) -> None:
    """Insert one smart-meter reading."""
    with get_db() as conn:
        conn.execute(
            "INSERT INTO readings(timestamp, power_kw, solar_kw, battery_pct,"
            " battery_flow_kw, grid_kw) VALUES (?, ?, ?, ?, ?, ?)",
            (ts, power_kw, solar_kw, battery_pct, battery_flow_kw, grid_kw),
        )


def count_readings() -> int:
    with get_db() as conn:
        return conn.execute("SELECT COUNT(*) AS n FROM readings").fetchone()["n"]


def fetch_since(cutoff: str) -> list[sqlite3.Row]:
    """Return all readings with timestamp >= cutoff, ascending."""
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM readings WHERE timestamp >= ? ORDER BY timestamp ASC",
            (cutoff,),
        ).fetchall()


def fetch_all() -> list[sqlite3.Row]:
    """Return every reading, ascending (used to train the forecast model)."""
    with get_db() as conn:
        return conn.execute("SELECT * FROM readings ORDER BY timestamp ASC").fetchall()


def prune_older_than(keep_days: int = 7) -> None:
    """Delete rows older than keep_days so the database stays small."""
    import datetime

    cutoff = (datetime.datetime.now() - datetime.timedelta(days=keep_days)).strftime(
        "%Y-%m-%dT%H:%M:%S"
    )
    with get_db() as conn:
        conn.execute("DELETE FROM readings WHERE timestamp < ?", (cutoff,))
        conn.execute("DELETE FROM stabilizer_readings WHERE timestamp < ?", (cutoff,))


def insert_stabilizer(
    ts: str,
    voltage_v: float,
    current_a: float,
    frequency_hz: float,
    load_pct: float,
    status: str,
) -> None:
    """Insert one stabilizer (voltage/current/frequency/load) reading."""
    with get_db() as conn:
        conn.execute(
            "INSERT INTO stabilizer_readings(timestamp, voltage_v, current_a,"
            " frequency_hz, load_pct, status) VALUES (?, ?, ?, ?, ?, ?)",
            (ts, voltage_v, current_a, frequency_hz, load_pct, status),
        )


def fetch_stabilizer_since(cutoff: str) -> list[sqlite3.Row]:
    """Return all stabilizer readings with timestamp >= cutoff, ascending."""
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM stabilizer_readings WHERE timestamp >= ?"
            " ORDER BY timestamp ASC",
            (cutoff,),
        ).fetchall()


def fetch_stabilizer_latest() -> sqlite3.Row | None:
    """Return the most recent stabilizer reading (or None if empty)."""
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM stabilizer_readings ORDER BY id DESC LIMIT 1"
        ).fetchone()