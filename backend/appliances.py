"""Realistic appliance-level smart-meter simulator + energy calculations.

Extends the whole-home simulator (simulator.py) with per-appliance
behavioral metering for the capstone appliance set:

  AC, Refrigerator, TV, Washing Machine, Water Heater, Lights,
  Computer, Microwave, Fan

Readings follow realistic behavioral patterns (time-of-day windows,
duty cycles, heat-driven AC load) instead of pure random noise. Every
generated reading goes through :mod:`energy` to convert raw electrical
quantities into proper P = V*I*PF power and kWh energy.

All generators accept a ``random.Random`` instance so results are
reproducible in tests and demo data.
"""

from __future__ import annotations

import json
import math
import random as _random
from datetime import datetime, timedelta

import energy
import store

HOME_ID = "HOME-001"
INTERVAL_MINUTES = 15  # readings cadence for the appliance meter

# appliance_id, name, category, rated power kW, kW spread, usage windows
# (hours, end-exclusive, wraps past midnight), flexible flag, power factor.
CATALOG = [
    {"appliance_id": "ac", "name": "AC", "category": "cooling",
     "rated_power": 1.8, "min_kw": 1.5, "max_kw": 2.2,
     "windows": [(13, 16), (18, 23.5)], "flexible": 0, "pf": 0.92,
     "duty": 0.92},
    {"appliance_id": "refrigerator", "name": "Refrigerator",
     "category": "essential", "rated_power": 0.2, "min_kw": 0.1,
     "max_kw": 0.3, "windows": [(0, 24)], "flexible": 0, "pf": 0.85,
     "duty": 0.5},
    {"appliance_id": "tv", "name": "TV", "category": "entertainment",
     "rated_power": 0.12, "min_kw": 0.08, "max_kw": 0.15,
     "windows": [(7, 9), (19, 23.5)], "flexible": 0, "pf": 0.95,
     "duty": 0.85},
    {"appliance_id": "washing-machine", "name": "Washing Machine",
     "category": "laundry", "rated_power": 0.6, "min_kw": 0.4,
     "max_kw": 0.8, "windows": [(8, 10), (20, 22)], "flexible": 1,
     "pf": 0.88, "duty": 0.4},
    {"appliance_id": "water-heater", "name": "Water Heater",
     "category": "heating", "rated_power": 2.0, "min_kw": 1.5,
     "max_kw": 2.5, "windows": [(6, 8), (19, 22)], "flexible": 1,
     "pf": 0.98, "duty": 0.6},
    {"appliance_id": "lights", "name": "Lights", "category": "lighting",
     "rated_power": 0.08, "min_kw": 0.02, "max_kw": 0.1,
     "windows": [(5.5, 8), (17.5, 23.5)], "flexible": 0, "pf": 0.97,
     "duty": 0.92},
    {"appliance_id": "computer", "name": "Computer", "category": "office",
     "rated_power": 0.18, "min_kw": 0.1, "max_kw": 0.25,
     "windows": [(9, 18)], "flexible": 0, "pf": 0.94, "duty": 0.8},
    {"appliance_id": "microwave", "name": "Microwave", "category": "kitchen",
     "rated_power": 1.1, "min_kw": 0.9, "max_kw": 1.3,
     "windows": [(7.5, 9), (12.5, 14), (19.5, 21)], "flexible": 0,
     "pf": 0.9, "duty": 0.15},
    {"appliance_id": "fan", "name": "Fan", "category": "cooling",
     "rated_power": 0.06, "min_kw": 0.04, "max_kw": 0.08,
     "windows": [(0, 24)], "flexible": 0, "pf": 0.85, "duty": 0.65},
]


def catalog_appliances() -> list[dict]:
    """Appliance catalogue rows for the demo home."""
    return [
        {
            "appliance_id": a["appliance_id"],
            "home_id": HOME_ID,
            "name": a["name"],
            "category": a["category"],
            "rated_power": a["rated_power"],
            "status": "active",
            "usage_schedule": json.dumps(a["windows"]),
            "flexible": a["flexible"],
            "created_at": "",
        }
        for a in CATALOG
    ]


def spec_for(appliance_id: str) -> dict:
    """Return the behavioral spec for one appliance."""
    return next(c for c in CATALOG if c["appliance_id"] == appliance_id)


def _in_window(hour: float, windows: list[tuple[float, float]]) -> bool:
    for lo, hi in windows:
        if lo <= hi:
            if lo <= hour < hi:
                return True
        elif hour >= lo or hour < hi:  # wraps past midnight
            return True
    return False


def ambient_heat_index(hour: float) -> float:
    """Synthetic outdoor heat index (0..1, peaks ~15:00) driving AC load."""
    return max(0.0, math.sin((hour - 6) / 13.0 * math.pi))


def appliance_power_kw(app: dict, hour: float, rng: _random.Random,
                       ambient_heat: float = 0.0) -> float:
    """Power draw (kW) for an appliance at a given hour.

    0.0 when the appliance is off. When on, the draw follows the appliance's
    rated power with a duty cycle (fridge compressor cycling, microwave
    bursts) and a small heat-driven spread (AC works harder when hot).
    """
    windows = [(float(w[0]), float(w[1])) for w in json.loads(app["usage_schedule"])]
    if not _in_window(hour, windows):
        return 0.0
    spec = spec_for(app["appliance_id"])
    spread = spec["min_kw"] + rng.random() * (spec["max_kw"] - spec["min_kw"])
    # Duty cycle: cycling appliances only draw power part of the time.
    if rng.random() > spec["duty"]:
        return 0.0
    # Heat-sensitive appliances (AC, fridge, fan) ramp with ambient heat.
    heat_factor = 1.0
    if spec["appliance_id"] in ("ac", "refrigerator", "fan"):
        heat_factor = 1.0 + 0.12 * ambient_heat
    return round(min(spread * heat_factor, spec["max_kw"] * 1.05), 3)


def generate_reading(ts: datetime, rng: _random.Random,
                     force_anomaly: str | None = None) -> list[dict]:
    """Generate one set of per-appliance readings at timestamp ``ts``.

    Returns a list of rows (one per active appliance) containing raw
    electrical quantities plus calculated energy. ``force_anomaly`` names an
    appliance whose draw is multiplied (simulating a fault) for anomaly demos.
    """
    hour = ts.hour + ts.minute / 60.0
    heat = ambient_heat_index(hour)
    rows: list[dict] = []
    for app in catalog_appliances():
        kw = appliance_power_kw(app, hour, rng, heat)
        if force_anomaly == app["appliance_id"] and kw > 0:
            kw = round(min(kw * 2.8, kw + 2.6), 3)
        if kw <= 0:
            continue
        row = energy.meter_reading(
            power_kw=kw, hours=INTERVAL_MINUTES / 60.0,
            power_factor=spec_for(app["appliance_id"])["pf"],
            voltage=230.0 + rng.uniform(-4.0, 4.0),
            frequency=50.0 + rng.uniform(-0.05, 0.05),
            timestamp=ts, home_id=HOME_ID, appliance_id=app["appliance_id"],
        )
        rows.append(row)
    return rows


def generate_history(days: int, rng: _random.Random | None = None,
                     anomaly_days: dict[int, str] | None = None) -> int:
    """Generate ``days`` of realistic per-appliance history ending now.

    ``anomaly_days`` maps day-offset-from-end -> appliance id to inject a
    controlled anomaly (2.8x draw) so anomaly detection can be demonstrated.
    Returns the number of readings inserted.
    """
    rng = rng or _random.Random(42)
    anomaly_days = anomaly_days or {}
    now = datetime.now().replace(second=0, microsecond=0)
    start = now - timedelta(days=days)
    start = start.replace(minute=0)
    total_steps = int((now - start).total_seconds() // 60) // INTERVAL_MINUTES
    inserted = 0
    buffer: list[dict] = []
    for step in range(total_steps):
        ts = start + timedelta(minutes=INTERVAL_MINUTES * step)
        day_offset = (now.date() - ts.date()).days
        force = anomaly_days.get(day_offset)
        buffer.extend(generate_reading(ts, rng, force_anomaly=force))
    inserted = store.insert_appliance_readings(buffer)
    return inserted


def generate_live_hours(hours: int, rng: _random.Random | None = None) -> int:
    """Generate readings for the last ``hours`` hours (smart-meter click)."""
    rng = rng or _random.Random()
    now = datetime.now().replace(second=0, microsecond=0)
    start = now - timedelta(hours=hours)
    steps = int(timedelta(hours=hours).total_seconds() // 60) // INTERVAL_MINUTES
    buffer: list[dict] = []
    for step in range(steps):
        ts = start + timedelta(minutes=INTERVAL_MINUTES * step)
        buffer.extend(generate_reading(ts, rng))
    return store.insert_appliance_readings(buffer)

