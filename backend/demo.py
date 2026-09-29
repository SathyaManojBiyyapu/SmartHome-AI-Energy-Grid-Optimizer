"""Capstone demo-data generator: realistic per-appliance smart-meter history.

Behavioural model (NOT random numbers - reproducible with a fixed seed):

  AC            1.5-2.2 kW, high probability 18:00-23:00 (+ hot afternoon)
  Refrigerator  intermittent duty cycle, 0.10-0.30 kW, always available
  TV            0.08-0.15 kW, evening-weighted
  Washing Mach. 0.4-0.8 kW, short 2-3 h runs, 2-3 days/week (flexible)
  Water Heater  1.5-2.5 kW, morning 06-08 and evening 19-21 (flexible)
  Lights        0.02-0.10 kW each, evening ramp
  Computer      0.15-0.35 kW, work hours + evening
  Microwave     0.9-1.2 kW, meal times, very short bursts
  Fan           0.05-0.08 kW, night-weighted

Readings are generated on a 15-minute grid using P = V*I*PF semantics, then
cleaned through the energy.preprocess_readings pipeline before persistence.
Controlled anomalies (AC fault, water-heater overuse, TV standby surge) are
injected on specific days so the anomaly detector has true positives.

Also provides: "simulate smart meter" for the last N hours, a live anomaly
injection, and daily-aggregate recomputation from raw readings.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta

import energy
import store

DEMO_HOME_ID = "HOME-001"

DEFAULT_HOME = {
    "home_id": DEMO_HOME_ID,
    "owner_id": "user-001",
    "location": "Chennai, India",
    "electricity_provider": "TNEB",
    "tariff_per_kwh": 8.0,
    # ~1 500-1 900 kWh/month for this 9-appliance home at Rs 8/kWh.
    "monthly_budget": 15000.0,
    "created_at": "2026-08-01T00:00:00",
}

APPLIANCE_CATALOG = [
    {
        "appliance_id": "ac", "name": "AC", "category": "cooling",
        "rated_power": 2.2, "flexible": 0,
        "kw_range": (1.5, 2.2), "windows": [(18, 23)],
        "extra_windows": [(13, 16)], "extra_prob": 0.25, "base_prob": 0.10,
    },
    {
        "appliance_id": "refrigerator", "name": "Refrigerator",
        "category": "kitchen", "rated_power": 0.3, "flexible": 0,
        "kw_range": (0.10, 0.30), "windows": None, "base_prob": 0.45,
        "extra_windows": None, "extra_prob": 0.0,
    },
    {
        "appliance_id": "tv", "name": "TV", "category": "entertainment",
        "rated_power": 0.15, "flexible": 0,
        "kw_range": (0.08, 0.15), "windows": [(19, 23)],
        "extra_windows": [(11, 14)], "extra_prob": 0.20, "base_prob": 0.08,
    },
    {
        "appliance_id": "washing-machine", "name": "Washing Machine",
        "category": "laundry", "rated_power": 0.8, "flexible": 1,
        "kw_range": (0.4, 0.8), "windows": [(10, 12)],
        "extra_windows": None, "extra_prob": 0.0, "base_prob": 0.0,
        "runs_per_week": 2.5, "run_hours": 2,
    },
    {
        "appliance_id": "water-heater", "name": "Water Heater",
        "category": "heating", "rated_power": 2.5, "flexible": 1,
        "kw_range": (1.5, 2.5), "windows": [(6, 8), (19, 21)],
        "extra_windows": None, "extra_prob": 0.0, "base_prob": 0.15,
    },
    {
        "appliance_id": "lights", "name": "Lights", "category": "lighting",
        "rated_power": 0.10, "flexible": 0,
        "kw_range": (0.02, 0.10), "windows": [(18, 23)],
        "extra_windows": [(5, 7)], "extra_prob": 0.5, "base_prob": 0.12,
    },
    {
        "appliance_id": "computer", "name": "Computer", "category": "office",
        "rated_power": 0.35, "flexible": 0,
        "kw_range": (0.15, 0.35), "windows": [(9, 12), (20, 23)],
        "extra_windows": None, "extra_prob": 0.0, "base_prob": 0.08,
    },
    {
        "appliance_id": "microwave", "name": "Microwave", "category": "kitchen",
        "rated_power": 1.2, "flexible": 0,
        "kw_range": (0.9, 1.2), "windows": [(8, 9), (13, 14), (20, 21)],
        "extra_windows": None, "extra_prob": 0.0, "base_prob": 0.12,
    },
    {
        "appliance_id": "fan", "name": "Fan", "category": "cooling",
        "rated_power": 0.08, "flexible": 0,
        "kw_range": (0.05, 0.08), "windows": [(22, 24), (0, 6)],
        "extra_windows": [(12, 16)], "extra_prob": 0.4, "base_prob": 0.10,
    },
]

SEED_DAYS = 30
STEP_MINUTES = 15
HOURS_PER_STEP = STEP_MINUTES / 60.0

# Voltage / power-factor behaviour (230 V nominal grid, PF 0.85-0.98).
VOLTAGE_MEAN = 230.0
VOLTAGE_JITTER = 2.5
PF_RANGE = (0.85, 0.97)
FREQ_JITTER = 0.05


def _in_window(hour: float, lo: int, hi: int) -> bool:
    if lo <= hi:
        return lo <= hour < hi
    return hour >= lo or hour < hi  # wraps past midnight


def _watts(app: dict, rng: random.Random, hour: float, on_prob: float) -> float:
    """Instantaneous power (kW) for an appliance currently running."""
    lo, hi = app["kw_range"]
    # Day-shape: slightly stronger draw in the evening for cooling loads.
    shape = 1.0 + 0.08 * math_sin_signal(hour)
    kw = rng.uniform(lo, hi) * min(1.15, shape)
    return kw if on_prob > 0 else rng.uniform(lo, hi)


def math_sin_signal(hour: float) -> float:
    return (1.0 - abs(hour - 19.0) / 12.0) if abs(hour - 19.0) <= 12 else -0.2


def _is_on(app: dict, rng: random.Random, hour: float) -> bool:
    """Behavioural on/off decision for one 15-minute interval."""
    if app["appliance_id"] == "refrigerator":
        # Intermittent compressor duty cycle (~45% on).
        return rng.random() < 0.45
    if _in_window(hour, *app["windows"][0]):
        return rng.random() < 0.85
    for w in app.get("extra_windows") or []:
        if _in_window(hour, *w):
            return rng.random() < app["extra_prob"]
    return rng.random() < app.get("base_prob", 0.0)


def _washing_on(state: dict, rng: random.Random, ts: datetime) -> bool:
    """Washing machine: 2-3 runs/week, 2h duration starting mid-morning."""
    week = ts.isocalendar()[1]
    key = f"{ts.year}-W{week:02d}"
    if key not in state:
        state[key] = sorted(
            rng.sample(range(7), k=max(1, round(rng.uniform(1.5, 3))))
        )
        state[key + "-hour"] = rng.choice([9, 10, 11])
    if ts.weekday() not in state[key]:
        return False
    start = state[key + "-hour"]
    return start <= ts.hour < start + 2


def hour_of(ts: datetime) -> float:
    return ts.hour + ts.minute / 60.0


def _anomalies_for(ts: datetime) -> dict[str, float | None]:
    """Controlled anomaly power (kW) overrides keyed by appliance.

    Returns {} on normal days. Injected anomalies:
      - 5 days ago 19:00-21:00: AC fault draws ~4.5 kW (spec example)
      - 3 days ago 06:00-09:00: water heater left ON ~3h extra
      - 8 days ago 20:00-23:00: TV + laptop surge combination ~0.45 kW
    """
    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    out: dict[str, float | None] = {}
    days = (ts - now).days
    if days == -5 and 19 <= ts.hour < 21:
        out["ac"] = 4.5
    if days == -3 and 6 <= ts.hour < 9:
        out["water-heater"] = 2.2  # heater stuck on all morning
    if days == -8 and 20 <= ts.hour < 23:
        out["tv"] = 0.45
    return out


def generate_readings(home_id: str, days: int = SEED_DAYS,
                      seed: int = 42, end: datetime | None = None) -> list[dict]:
    """Generate per-appliance readings for the past ``days`` days."""
    rng = random.Random(seed)
    end = (end or datetime.now()).replace(second=0, microsecond=0)
    # Align the end to the next 15-min boundary so the live meter continues
    # seamlessly from the generated history.
    end = end + timedelta(minutes=(STEP_MINUTES - end.minute % STEP_MINUTES))
    start = end - timedelta(days=days)
    steps = days * 24 * (60 // STEP_MINUTES)

    running: dict[str, bool] = {}
    washing_state: dict = {}
    rows: list[dict] = []
    for step in range(steps):
        ts = start + timedelta(minutes=step * STEP_MINUTES)
        hour = hour_of(ts)
        anomaly = _anomalies_for(ts)
        for app in APPLIANCE_CATALOG:
            app_id = app["appliance_id"]
            if app_id in anomaly:
                on, kw = True, anomaly[app_id]
            elif app_id == "washing-machine":
                on = _washing_on(washing_state, rng, ts)
                kw = None
            else:
                on = _is_on(app, rng, hour)
                kw = None
            if not on:
                running[app_id] = False
                continue
            if kw is None:
                kw = _watts(app, rng, hour, on_prob=1.0)
            rows.append(energy.meter_reading(
                power_kw=kw,
                hours=HOURS_PER_STEP,
                power_factor=rng.uniform(*PF_RANGE),
                voltage=rng.gauss(VOLTAGE_MEAN, VOLTAGE_JITTER),
                frequency=50.0 + rng.gauss(0.0, FREQ_JITTER),
                timestamp=ts,
                home_id=home_id,
                appliance_id=app_id,
            ))
    return rows


def ensure_catalog(home_id: str = DEMO_HOME_ID) -> None:
    """Seed the demo home + appliance catalogue (idempotent)."""
    home = dict(DEFAULT_HOME)
    home["home_id"] = home_id
    store.upsert_home(home)
    now = datetime.now().strftime(energy.TS_FORMAT)
    store.upsert_appliances(home_id, [
        {
            "appliance_id": a["appliance_id"],
            "name": a["name"],
            "category": a["category"],
            "rated_power": a["rated_power"],
            "status": "active",
            "usage_schedule": str(a.get("windows") or "[]"),
            "flexible": a.get("flexible", 0),
            "created_at": now,
        }
        for a in APPLIANCE_CATALOG
    ])
    if store.fetch_user("user-001") is None:
        store.upsert_user({
            "uid": "user-001",
            "name": "Demo User",
            "email": "user@demo.com",
            "role": "user",
            "home_id": home_id,
            "created_at": now,
        })


def recompute_daily(home_id: str = DEMO_HOME_ID,
                    tariff: float | None = None) -> list[dict]:
    """Rebuild daily_energy aggregates from raw readings (no hardcoding)."""
    home = store.fetch_home(home_id)
    rate = tariff if tariff is not None else (
        home["tariff_per_kwh"] if home else DEFAULT_HOME["tariff_per_kwh"]
    )
    rows = [dict(r) for r in store.fetch_appliance_readings(home_id)]
    daily = energy.daily_consumption(rows)
    aggregates = []
    for d in daily:
        day_rows = [
            r for r in rows if str(r["timestamp"]).startswith(d["date"])
        ]
        peak = energy.peak_hour_analysis(day_rows)
        aggregates.append({
            "date": d["date"],
            "total_kwh": d["kwh"],
            "estimated_cost": round(energy.cost(d["kwh"], rate), 2),
            "peak_kwh": peak["peak_kwh"],
            "peak_hour": peak["peak_hour"] if peak["peak_hour"] is not None else 0,
        })
    store.replace_daily_energy(home_id, aggregates)
    return aggregates


def seed_demo(home_id: str = DEMO_HOME_ID, days: int = SEED_DAYS,
              seed: int = 42) -> dict:
    """Full demo setup: catalog + N days of readings + aggregates + grid."""
    ensure_catalog(home_id)
    rows = generate_readings(home_id, days=days, seed=seed)
    report = energy.preprocess_readings(rows)
    inserted = store.insert_appliance_readings(report["rows"])
    aggregates = recompute_daily(home_id)

    import grid as grid_mod
    grid_mod.simulate_history(days=max(7, days))

    return {
        "home_id": home_id,
        "days": days,
        "readings_generated": len(rows),
        "readings_inserted": inserted,
        "preprocessing": report["report"],
        "daily_aggregates": len(aggregates),
    }


def simulate_smart_meter(home_id: str = DEMO_HOME_ID, hours: int = 24) -> dict:
    """Generate fresh readings for the last ``hours`` (Simulate Smart Meter)."""
    ensure_catalog(home_id)
    rng = random.Random()
    now = datetime.now().replace(second=0, microsecond=0)
    steps = max(1, hours) * (60 // STEP_MINUTES)
    rows: list[dict] = []
    for step in range(steps, 0, -1):
        ts = now - timedelta(minutes=step * STEP_MINUTES)
        hour = hour_of(ts)
        for app in APPLIANCE_CATALOG:
            if not _is_on(app, rng, hour):
                continue
            rows.append(energy.meter_reading(
                power_kw=_watts(app, rng, hour, on_prob=1.0),
                hours=HOURS_PER_STEP,
                power_factor=rng.uniform(*PF_RANGE),
                voltage=rng.gauss(VOLTAGE_MEAN, VOLTAGE_JITTER),
                frequency=50.0 + rng.gauss(0.0, FREQ_JITTER),
                timestamp=ts,
                home_id=home_id,
                appliance_id=app["appliance_id"],
            ))
    report = energy.preprocess_readings(rows)
    inserted = store.insert_appliance_readings(report["rows"])
    recompute_daily(home_id)
    return {
        "home_id": home_id,
        "hours": hours,
        "readings_generated": len(rows),
        "readings_inserted": inserted,
        "preprocessing": report["report"],
    }


def create_anomaly(home_id: str = DEMO_HOME_ID,
                   appliance_id: str = "ac") -> dict:
    """Inject a live HIGH-severity anomaly right now (demo button).

    Draws ~2x the appliance's rated power for the current hour, persists the
    readings, and stores an anomaly record + alert so the dashboard reacts
    immediately (the offline detector will confirm it on the next run).
    """
    ensure_catalog(home_id)
    app = next(
        (a for a in APPLIANCE_CATALOG if a["appliance_id"] == appliance_id),
        APPLIANCE_CATALOG[0],
    )
    app_id = app["appliance_id"]
    rng = random.Random()
    now = datetime.now().replace(second=0, microsecond=0)
    ts = now.replace(minute=0, second=0)
    anomalous_kw = app["rated_power"] * 2.0  # ~200% of rated power
    rows = []
    while True:
        ts += timedelta(minutes=STEP_MINUTES)
        if ts > now:
            break
        rows.append(energy.meter_reading(
            power_kw=anomalous_kw,
            hours=HOURS_PER_STEP,
            power_factor=0.92,
            voltage=rng.gauss(VOLTAGE_MEAN, VOLTAGE_JITTER),
            frequency=50.0 + rng.gauss(0.0, FREQ_JITTER),
            timestamp=ts,
            home_id=home_id,
            appliance_id=app_id,
        ))
    store.insert_appliance_readings(rows)

    expected_kw = sum(app["kw_range"]) / 2.0
    deviation_pct = round(100.0 * (anomalous_kw - expected_kw) / expected_kw)
    description = anomaly_explanation(
        app["name"], anomalous_kw, expected_kw, now.hour
    )
    score = min(1.0, deviation_pct / 150.0)
    severity = severity_for(score, deviation_pct)
    store.insert_anomalies(home_id, [{
        "appliance_id": app_id,
        "timestamp": now.strftime(energy.TS_FORMAT),
        "actual_usage": round(anomalous_kw, 3),
        "expected_usage": round(expected_kw, 3),
        "anomaly_score": round(score, 3),
        "severity": severity,
        "method": "live_injection",
        "description": description,
    }])
    store.insert_alerts([{
        "home_id": home_id,
        "severity": severity,
        "title": f"{app['name']} anomaly detected",
        "message": description,
        "source": "anomaly",
        "created_at": now.strftime(energy.TS_FORMAT),
    }])
    recompute_daily(home_id)
    return {
        "home_id": home_id,
        "appliance_id": app_id,
        "appliance": app["name"],
        "actual_kw": round(anomalous_kw, 3),
        "expected_kw": round(expected_kw, 3),
        "deviation_pct": deviation_pct,
        "severity": severity,
        "description": description,
        "readings_inserted": len(rows),
    }


def anomaly_explanation(name: str, actual_kw: float, expected_kw: float,
                        hour: int) -> str:
    """Human-readable explanation computed from the data (never faked)."""
    pct = round(100.0 * (actual_kw - expected_kw) / expected_kw) \
        if expected_kw > 0 else 100
    return (
        f"{name} consumption is approximately {abs(pct)}% above its normal "
        f"historical pattern for the {hour:02d}:00 time period."
    )


def severity_for(score: float, deviation_pct: float) -> str:
    if score >= 0.9 or deviation_pct >= 150:
        return "CRITICAL"
    if score >= 0.75 or deviation_pct >= 90:
        return "HIGH"
    if score >= 0.6 or deviation_pct >= 45:
        return "MEDIUM"
    return "LOW"

