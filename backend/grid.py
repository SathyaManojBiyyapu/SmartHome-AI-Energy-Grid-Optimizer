"""Simulated electricity grid layer.

Models the external grid the home is connected to: demand level, grid load,
electricity price and carbon intensity. Four states drive dynamic pricing
(all price levels configurable via /api/grid/config):

  LOW_DEMAND  -> base tariff
  NORMAL      -> standard tariff
  HIGH_DEMAND -> surcharge
  CRITICAL    -> heavy surcharge

Grid load follows a realistic double-peak (morning + evening) demand curve
so the dashboard's Grid Monitor behaves like a real utility feed.
"""

from __future__ import annotations

import math
import random as _random
from datetime import datetime, timedelta

import store

# Timestamp format used by every stored grid_condition row.
TS_FORMAT = "%Y-%m-%dT%H:%M:%S"

# A stored "current" condition older than this is considered stale and a fresh
# one is generated, so the Grid Monitor always reflects the present moment
# even if the backend has been idle.
STALE_AFTER_MINUTES = 15.0

# Default price configuration (currency/kWh) - editable through the API.
DEFAULT_PRICE_CONFIG = {
    "LOW_DEMAND": 5.0,
    "NORMAL": 7.0,
    "HIGH_DEMAND": 9.0,
    "CRITICAL": 12.0,
}

PRICE_CONFIG: dict[str, float] = dict(DEFAULT_PRICE_CONFIG)

# Demand-level thresholds on the 0..100 grid-load scale.
LOAD_THRESHOLDS = {
    "LOW_DEMAND": 35.0,
    "NORMAL": 65.0,
    "HIGH_DEMAND": 85.0,
    "CRITICAL": 101.0,
}

CARBON_INTENSITY = {  # gCO2/kWh per state
    "LOW_DEMAND": 320.0,
    "NORMAL": 410.0,
    "HIGH_DEMAND": 520.0,
    "CRITICAL": 640.0,
}


def set_price_config(config: dict[str, float]) -> dict[str, float]:
    """Update the price table (validated)."""
    for level, price in config.items():
        if level not in DEFAULT_PRICE_CONFIG:
            raise ValueError(f"unknown demand level: {level}")
        if not 0 < float(price) <= 100:
            raise ValueError(f"price for {level} must be within (0, 100]")
        PRICE_CONFIG[level] = float(price)
    return dict(PRICE_CONFIG)


def price_for(demand_level: str) -> float:
    return PRICE_CONFIG.get(demand_level, PRICE_CONFIG["NORMAL"])


def level_for_load(grid_load: float) -> str:
    """Map a 0..100 grid-load percentage to a demand level."""
    if grid_load < LOAD_THRESHOLDS["LOW_DEMAND"]:
        return "LOW_DEMAND"
    if grid_load < LOAD_THRESHOLDS["NORMAL"]:
        return "NORMAL"
    if grid_load < LOAD_THRESHOLDS["HIGH_DEMAND"]:
        return "HIGH_DEMAND"
    return "CRITICAL"


def daily_load_curve(hour: float) -> float:
    """Grid load (0..100%) for an hour of day - double-peak utility curve.

    Morning ramp ~7-9h, evening peak ~18-21h, overnight minimum ~3-4h.
    """
    morning = math.exp(-((hour - 8.0) ** 2) / 5.0) * 30.0
    evening = math.exp(-((hour - 19.5) ** 2) / 7.0) * 55.0
    base = 30.0 + 8.0 * math.sin((hour - 3.0) / 24.0 * 2.0 * math.pi)
    return min(98.0, max(8.0, base + morning + evening))


def grid_state(ts: datetime, rng: _random.Random | None = None,
               force_level: str | None = None) -> dict:
    """Compute the grid condition at timestamp ``ts``.

    ``force_level`` pins the state (used by "Simulate Peak Grid" demo step).
    """
    hour = ts.hour + ts.minute / 60.0
    load = daily_load_curve(hour)
    if rng is not None:
        load = min(99.0, max(5.0, load + rng.uniform(-3.0, 3.0)))
    level = force_level or level_for_load(load)
    price = price_for(level)
    carbon = CARBON_INTENSITY[level]
    if level == "CRITICAL":
        status = "Utilities are curtailing non-essential load."
    elif level == "HIGH_DEMAND":
        status = "Peak pricing active - shift flexible loads."
    elif level == "LOW_DEMAND":
        status = "Cheap, clean window - ideal for flexible loads."
    else:
        status = "Grid operating within normal parameters."
    return {
        "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%S"),
        "demand_level": level,
        "grid_load": round(load, 1),
        "electricity_price": round(price, 2),
        "carbon_intensity": round(carbon, 1),
        "status": status,
    }


def persist_grid_state(state: dict) -> None:
    store.insert_grid_condition(
        state["timestamp"], state["demand_level"], state["grid_load"],
        state["electricity_price"], state["carbon_intensity"], state["status"],
    )


def _age_minutes(ts: str) -> float | None:
    """How old a stored grid condition is, in minutes (None if unparseable)."""
    try:
        parsed = datetime.strptime(ts, TS_FORMAT)
    except (TypeError, ValueError):
        return None
    return (datetime.now() - parsed).total_seconds() / 60.0


def current_state(force_level: str | None = None) -> dict:
    """Latest grid condition, generating + persisting a fresh one if needed.

    A stored condition is reused only while it is younger than
    ``STALE_AFTER_MINUTES``; otherwise the grid is re-sampled so the dashboard
    KPI and the Grid Monitor never show a stale demand level/price.
    """
    if force_level is None:
        existing = store.fetch_latest_grid_condition()
        if existing is not None:
            age = _age_minutes(str(existing["timestamp"]))
            if age is not None and age <= STALE_AFTER_MINUTES:
                return dict(existing)
    state = grid_state(datetime.now(), _random.Random(), force_level)
    persist_grid_state(state)
    return state


def simulate_history(days: int = 7, step_hours: int = 1) -> int:
    """Populate grid_conditions history (hourly) for the past ``days``.

    The rewritten window is cleared first, so calling this repeatedly (every
    demo seed, every restart) does not accumulate duplicate history rows.
    """
    rng = _random.Random(7)
    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    steps = days * 24 // step_hours
    rows = []
    for step in range(steps, 0, -1):
        ts = now - timedelta(hours=step * step_hours)
        state = grid_state(ts, rng)
        rows.append((
            state["timestamp"], state["demand_level"], state["grid_load"],
            state["electricity_price"], state["carbon_intensity"],
            state["status"],
        ))

    from database import get_db

    window_start = (now - timedelta(hours=steps * step_hours)).strftime(TS_FORMAT)
    store.clear_grid_conditions_since(window_start)
    with get_db() as conn:
        conn.executemany(
            "INSERT INTO grid_conditions(timestamp, demand_level, grid_load,"
            " electricity_price, carbon_intensity, status)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )
    return len(rows)
