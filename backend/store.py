"""Capstone data store: appliance-level metering + AI result collections.

Complements database.py (which owns the original whole-home readings and
stabilizer tables). All new Firestore-style collections live in the same
SQLite file, created from CAPSTONE_SCHEMA:

  homes, appliances, appliance_readings, daily_energy, forecasts,
  anomalies, recommendations, grid_conditions, alerts, users
"""

import sqlite3

from database import get_db

CAPSTONE_SCHEMA = """
CREATE TABLE IF NOT EXISTS homes (
    home_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    location TEXT NOT NULL,
    electricity_provider TEXT NOT NULL,
    tariff_per_kwh REAL NOT NULL,
    monthly_budget REAL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS appliances (
    appliance_id TEXT NOT NULL,
    home_id TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    rated_power REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    usage_schedule TEXT NOT NULL DEFAULT '[]',
    flexible INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    PRIMARY KEY (appliance_id, home_id)
);

CREATE TABLE IF NOT EXISTS appliance_readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reading_id TEXT NOT NULL,
    home_id TEXT NOT NULL,
    appliance_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    voltage_v REAL NOT NULL,
    current_a REAL NOT NULL,
    power_w REAL NOT NULL,
    energy_kwh REAL NOT NULL,
    power_factor REAL NOT NULL,
    frequency_hz REAL NOT NULL,
    is_anomaly INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_apr_ts ON appliance_readings(home_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_apr_app
    ON appliance_readings(home_id, appliance_id, timestamp);

CREATE TABLE IF NOT EXISTS daily_energy (
    home_id TEXT NOT NULL,
    date TEXT NOT NULL,
    total_kwh REAL NOT NULL,
    estimated_cost REAL NOT NULL,
    peak_kwh REAL NOT NULL,
    peak_hour INTEGER NOT NULL,
    PRIMARY KEY (home_id, date)
);

CREATE TABLE IF NOT EXISTS forecasts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    home_id TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    horizon_hours INTEGER NOT NULL,
    model TEXT NOT NULL,
    mae REAL,
    rmse REAL,
    r2 REAL,
    payload TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 0.8
);

CREATE TABLE IF NOT EXISTS anomalies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    home_id TEXT NOT NULL,
    appliance_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    actual_usage REAL NOT NULL,
    expected_usage REAL NOT NULL,
    anomaly_score REAL NOT NULL,
    severity TEXT NOT NULL,
    method TEXT NOT NULL,
    description TEXT NOT NULL,
    resolved INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    home_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    category TEXT NOT NULL,
    estimated_saving_kwh REAL NOT NULL DEFAULT 0,
    estimated_saving_money REAL NOT NULL DEFAULT 0,
    priority TEXT NOT NULL,
    appliance_id TEXT,
    recommended_time TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS grid_conditions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    demand_level TEXT NOT NULL,
    grid_load REAL NOT NULL,
    electricity_price REAL NOT NULL,
    carbon_intensity REAL NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    home_id TEXT,
    severity TEXT NOT NULL,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    source TEXT NOT NULL,
    created_at TEXT NOT NULL,
    read INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS users (
    uid TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL DEFAULT 'user',
    home_id TEXT,
    created_at TEXT NOT NULL
);
"""


def init_store() -> None:
    """Create the capstone tables if they do not exist yet."""
    with get_db() as conn:
        conn.executescript(CAPSTONE_SCHEMA)


# --- appliance readings ----------------------------------------------------
def insert_appliance_reading(row: dict) -> None:
    """Insert one per-appliance smart-meter reading."""
    with get_db() as conn:
        conn.execute(
            "INSERT INTO appliance_readings(reading_id, home_id, appliance_id,"
            " timestamp, voltage_v, current_a, power_w, energy_kwh, power_factor,"
            " frequency_hz, is_anomaly) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                row["reading_id"], row["home_id"], row["appliance_id"],
                row["timestamp"], row["voltage_v"], row["current_a"],
                row["power_w"], row["energy_kwh"], row["power_factor"],
                row["frequency_hz"], row.get("is_anomaly", 0),
            ),
        )


def insert_appliance_readings(rows: list[dict]) -> int:
    """Bulk-insert per-appliance readings; returns the count inserted."""
    with get_db() as conn:
        conn.executemany(
            "INSERT INTO appliance_readings(reading_id, home_id, appliance_id,"
            " timestamp, voltage_v, current_a, power_w, energy_kwh, power_factor,"
            " frequency_hz, is_anomaly) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (r["reading_id"], r["home_id"], r["appliance_id"], r["timestamp"],
                 r["voltage_v"], r["current_a"], r["power_w"], r["energy_kwh"],
                 r["power_factor"], r["frequency_hz"], r.get("is_anomaly", 0))
                for r in rows
            ],
        )
        return len(rows)


def fetch_appliance_readings(home_id: str, since: str | None = None,
                             appliance_id: str | None = None) -> list[sqlite3.Row]:
    """Return per-appliance readings ascending, optionally filtered."""
    query = "SELECT * FROM appliance_readings WHERE home_id = ?"
    params: list = [home_id]
    if since is not None:
        query += " AND timestamp >= ?"
        params.append(since)
    if appliance_id is not None:
        query += " AND appliance_id = ?"
        params.append(appliance_id)
    query += " ORDER BY timestamp ASC"
    with get_db() as conn:
        return conn.execute(query, params).fetchall()


def delete_appliance_readings(home_id: str, since: str | None = None) -> int:
    """Delete stored per-appliance readings (optionally only recent ones).

    Used when regenerating a window of history so the rewritten window never
    contains duplicate rows. Returns the number of rows removed.
    """
    query = "DELETE FROM appliance_readings WHERE home_id = ?"
    params: list = [home_id]
    if since is not None:
        query += " AND timestamp >= ?"
        params.append(since)
    with get_db() as conn:
        return conn.execute(query, params).rowcount


def latest_appliance_reading_ts(home_id: str) -> str | None:
    """Newest stored appliance-reading timestamp for a home (None if empty).

    Used by the startup bootstrap to decide whether the stored history still
    reaches "now" or needs its gap filled with fresh smart-meter data.
    """
    with get_db() as conn:
        row = conn.execute(
            "SELECT MAX(timestamp) AS ts FROM appliance_readings WHERE home_id = ?",
            (home_id,),
        ).fetchone()
    return row["ts"] if row is not None and row["ts"] else None


def count_appliance_readings(home_id: str | None = None) -> int:
    with get_db() as conn:
        if home_id is None:
            return conn.execute(
                "SELECT COUNT(*) AS n FROM appliance_readings").fetchone()["n"]
        return conn.execute(
            "SELECT COUNT(*) AS n FROM appliance_readings WHERE home_id = ?",
            (home_id,)).fetchone()["n"]


# --- appliance catalogue -----------------------------------------------------
def upsert_appliance(home_id: str, appliance: dict) -> None:
    """Insert or update an appliance catalogue entry."""
    with get_db() as conn:
        conn.execute(
            "INSERT INTO appliances(appliance_id, home_id, name, category,"
            " rated_power, status, usage_schedule, flexible, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(appliance_id, home_id) DO UPDATE SET"
            " name=excluded.name, category=excluded.category,"
            " rated_power=excluded.rated_power, status=excluded.status,"
            " usage_schedule=excluded.usage_schedule, flexible=excluded.flexible",
            (
                appliance["appliance_id"], home_id, appliance["name"],
                appliance["category"], appliance["rated_power"],
                appliance.get("status", "active"),
                appliance.get("usage_schedule", "[]"),
                int(appliance.get("flexible", 0)),
                appliance.get("created_at", ""),
            ),
        )


def upsert_appliances(home_id: str, appliances: list[dict]) -> None:
    for app in appliances:
        upsert_appliance(home_id, app)


def fetch_appliances(home_id: str) -> list[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM appliances WHERE home_id = ? ORDER BY appliance_id",
            (home_id,),
        ).fetchall()


def get_appliance(home_id: str, appliance_id: str) -> sqlite3.Row | None:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM appliances WHERE home_id = ? AND appliance_id = ?",
            (home_id, appliance_id),
        ).fetchone()


# --- daily energy aggregates -------------------------------------------------
def upsert_daily_energy(home_id: str, date: str, total_kwh: float,
                        cost: float, peak_kwh: float, peak_hour: int) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO daily_energy(home_id, date, total_kwh, estimated_cost,"
            " peak_kwh, peak_hour) VALUES (?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(home_id, date) DO UPDATE SET"
            " total_kwh=excluded.total_kwh, estimated_cost=excluded.estimated_cost,"
            " peak_kwh=excluded.peak_kwh, peak_hour=excluded.peak_hour",
            (home_id, date, total_kwh, cost, peak_kwh, peak_hour),
        )


def replace_daily_energy(home_id: str, rows: list[dict]) -> None:
    """Rewrite the daily_energy aggregates for a home (after regeneration)."""
    with get_db() as conn:
        conn.execute("DELETE FROM daily_energy WHERE home_id = ?", (home_id,))
        conn.executemany(
            "INSERT INTO daily_energy(home_id, date, total_kwh, estimated_cost,"
            " peak_kwh, peak_hour) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (home_id, r["date"], r["total_kwh"], r["estimated_cost"],
                 r["peak_kwh"], r["peak_hour"])
                for r in rows
            ],
        )


def fetch_daily_energy(home_id: str, since_date: str | None = None) -> list[sqlite3.Row]:
    query = "SELECT * FROM daily_energy WHERE home_id = ?"
    params: list = [home_id]
    if since_date is not None:
        query += " AND date >= ?"
        params.append(since_date)
    query += " ORDER BY date ASC"
    with get_db() as conn:
        return conn.execute(query, params).fetchall()


# --- forecasts ---------------------------------------------------------------
def save_forecast(home_id: str, generated_at: str, horizon_hours: int,
                  model: str, mae: float | None, rmse: float | None,
                  r2: float | None, payload: str, confidence: float) -> int:
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO forecasts(home_id, generated_at, horizon_hours, model,"
            " mae, rmse, r2, payload, confidence)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (home_id, generated_at, horizon_hours, model, mae, rmse, r2,
             payload, confidence),
        )
        return int(cur.lastrowid)


def fetch_latest_forecast(home_id: str,
                          horizon_hours: int | None = None) -> sqlite3.Row | None:
    with get_db() as conn:
        if horizon_hours is None:
            return conn.execute(
                "SELECT * FROM forecasts WHERE home_id = ?"
                " ORDER BY id DESC LIMIT 1", (home_id,)).fetchone()
        return conn.execute(
            "SELECT * FROM forecasts WHERE home_id = ? AND horizon_hours = ?"
            " ORDER BY id DESC LIMIT 1", (home_id, horizon_hours)).fetchone()


def count_forecasts(home_id: str | None = None) -> int:
    with get_db() as conn:
        if home_id is None:
            return conn.execute("SELECT COUNT(*) AS n FROM forecasts").fetchone()["n"]
        return conn.execute(
            "SELECT COUNT(*) AS n FROM forecasts WHERE home_id = ?",
            (home_id,)).fetchone()["n"]


# --- homes ---------------------------------------------------------------------
def upsert_home(home: dict) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO homes(home_id, owner_id, location, electricity_provider,"
            " tariff_per_kwh, monthly_budget, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(home_id) DO UPDATE SET"
            " owner_id=excluded.owner_id, location=excluded.location,"
            " electricity_provider=excluded.electricity_provider,"
            " tariff_per_kwh=excluded.tariff_per_kwh,"
            " monthly_budget=excluded.monthly_budget",
            (
                home["home_id"], home["owner_id"], home["location"],
                home["electricity_provider"], home["tariff_per_kwh"],
                home.get("monthly_budget"), home.get("created_at", ""),
            ),
        )


def fetch_home(home_id: str) -> sqlite3.Row | None:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM homes WHERE home_id = ?", (home_id,)
        ).fetchone()


def fetch_homes() -> list[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute("SELECT * FROM homes ORDER BY home_id").fetchall()


def update_tariff(home_id: str, tariff_per_kwh: float) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE homes SET tariff_per_kwh = ? WHERE home_id = ?",
            (tariff_per_kwh, home_id),
        )


# --- users ---------------------------------------------------------------------
def upsert_user(user: dict) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO users(uid, name, email, role, home_id, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(uid) DO UPDATE SET"
            " name=excluded.name, role=excluded.role, home_id=excluded.home_id",
            (
                user["uid"], user["name"], user["email"],
                user.get("role", "user"), user.get("home_id"),
                user.get("created_at", ""),
            ),
        )


def fetch_user(uid: str) -> sqlite3.Row | None:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE uid = ?", (uid,)
        ).fetchone()


def fetch_user_by_email(email: str) -> sqlite3.Row | None:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()


def fetch_users() -> list[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute("SELECT * FROM users ORDER BY created_at").fetchall()


# --- anomalies -------------------------------------------------------------------
def insert_anomalies(home_id: str, rows: list[dict]) -> int:
    """Persist anomaly rows; returns the number inserted."""
    if not rows:
        return 0
    with get_db() as conn:
        conn.executemany(
            "INSERT INTO anomalies(home_id, appliance_id, timestamp, actual_usage,"
            " expected_usage, anomaly_score, severity, method, description, resolved)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)",
            [
                (home_id, r["appliance_id"], r["timestamp"], r["actual_usage"],
                 r["expected_usage"], r["anomaly_score"], r["severity"],
                 r["method"], r["description"])
                for r in rows
            ],
        )
        return len(rows)


def fetch_anomalies(home_id: str, limit: int = 100,
                    resolved: int | None = None) -> list[sqlite3.Row]:
    query = "SELECT * FROM anomalies WHERE home_id = ?"
    params: list = [home_id]
    if resolved is not None:
        query += " AND resolved = ?"
        params.append(resolved)
    query += " ORDER BY timestamp DESC, id DESC LIMIT ?"
    params.append(limit)
    with get_db() as conn:
        return conn.execute(query, params).fetchall()


def clear_anomalies(home_id: str) -> None:
    with get_db() as conn:
        conn.execute("DELETE FROM anomalies WHERE home_id = ?", (home_id,))


def count_anomalies(home_id: str | None = None) -> int:
    with get_db() as conn:
        if home_id is None:
            return conn.execute("SELECT COUNT(*) AS n FROM anomalies").fetchone()["n"]
        return conn.execute(
            "SELECT COUNT(*) AS n FROM anomalies WHERE home_id = ?",
            (home_id,)).fetchone()["n"]


def resolve_anomaly(home_id: str, anomaly_id: int) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE anomalies SET resolved = 1 WHERE id = ? AND home_id = ?",
            (anomaly_id, home_id),
        )


# --- recommendations ---------------------------------------------------------------
def insert_recommendations(home_id: str, rows: list[dict]) -> int:
    """Replace stored recommendations for a home with ``rows``."""
    with get_db() as conn:
        conn.execute("DELETE FROM recommendations WHERE home_id = ?", (home_id,))
        conn.executemany(
            "INSERT INTO recommendations(home_id, title, description, category,"
            " estimated_saving_kwh, estimated_saving_money, priority, appliance_id,"
            " recommended_time, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (home_id, r["title"], r["description"], r["category"],
                 r.get("estimated_saving_kwh", 0.0),
                 r.get("estimated_saving_money", 0.0),
                 r["priority"], r.get("appliance_id"),
                 r.get("recommended_time"), r.get("created_at", ""))
                for r in rows
            ],
        )
        return len(rows)


def fetch_recommendations(home_id: str, limit: int = 50) -> list[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM recommendations WHERE home_id = ? ORDER BY id ASC LIMIT ?",
            (home_id, limit),
        ).fetchall()


# --- grid conditions -----------------------------------------------------------------
def insert_grid_condition(ts: str, demand_level: str, grid_load: float,
                          price: float, carbon: float, status: str) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO grid_conditions(timestamp, demand_level, grid_load,"
            " electricity_price, carbon_intensity, status)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (ts, demand_level, grid_load, price, carbon, status),
        )


def fetch_grid_conditions(limit: int = 100) -> list[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM grid_conditions ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()


def clear_grid_conditions_since(ts: str) -> int:
    """Delete grid conditions at/after ``ts`` so a rewritten window never
    duplicates hourly history rows. Returns the number of rows removed."""
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM grid_conditions WHERE timestamp >= ?", (ts,)
        )
        return cur.rowcount


def fetch_latest_grid_condition() -> sqlite3.Row | None:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM grid_conditions ORDER BY id DESC LIMIT 1"
        ).fetchone()


# --- alerts ---------------------------------------------------------------------------
def insert_alerts(rows: list[dict]) -> int:
    if not rows:
        return 0
    with get_db() as conn:
        conn.executemany(
            "INSERT INTO alerts(home_id, severity, title, message, source, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            [
                (r.get("home_id"), r["severity"], r["title"], r["message"],
                 r["source"], r.get("created_at", ""))
                for r in rows
            ],
        )
        return len(rows)


def fetch_alerts(home_id: str | None = None, limit: int = 50) -> list[sqlite3.Row]:
    with get_db() as conn:
        if home_id is None:
            return conn.execute(
                "SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return conn.execute(
            "SELECT * FROM alerts WHERE home_id = ? OR home_id IS NULL"
            " ORDER BY id DESC LIMIT ?",
            (home_id, limit),
        ).fetchall()


def clear_alerts(home_id: str | None = None) -> None:
    with get_db() as conn:
        if home_id is None:
            conn.execute("DELETE FROM alerts")
        else:
            conn.execute("DELETE FROM alerts WHERE home_id = ?", (home_id,))


# --- maintenance -------------------------------------------------------------------------
def delete_generated_data(home_id: str) -> None:
    """Remove all generated data for a home (keeps the catalogue + users)."""
    with get_db() as conn:
        for table in ("appliance_readings", "daily_energy", "anomalies",
                      "recommendations", "forecasts"):
            conn.execute(f"DELETE FROM {table} WHERE home_id = ?", (home_id,))
        conn.execute("DELETE FROM alerts WHERE home_id = ?", (home_id,))


def db_stats() -> dict:
    """Row counts for every collection (used by the admin health page)."""
    tables = {
        "homes": "homes", "appliances": "appliances",
        "appliance_readings": "appliance_readings", "readings": "readings",
        "stabilizer_readings": "stabilizer_readings",
        "daily_energy": "daily_energy", "forecasts": "forecasts",
        "anomalies": "anomalies", "recommendations": "recommendations",
        "grid_conditions": "grid_conditions", "alerts": "alerts",
        "users": "users",
    }
    stats: dict[str, int] = {}
    with get_db() as conn:
        for name, table in tables.items():
            stats[name] = conn.execute(
                f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
    return stats





