"""Energy physics + data preprocessing pipeline.

Electricity maths used across the whole application (never hardcoded on the
dashboard - every number on screen flows through these functions):

  Power (active):  P (W) = V (V) * I (A) * power_factor
  Energy:          E (kWh) = P (kW) * time (h)
  Cost:            Cost = E (kWh) * tariff (currency/kWh)

The preprocessing pipeline cleans raw smart-meter readings before analytics:
missing readings, duplicates, invalid/negative power, timestamp
normalisation and statistical outliers - then aggregates into hourly,
daily, weekly, appliance-wise and peak-hour consumption views.
"""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timedelta

RATED_VOLTAGE_V = 230.0
RATED_FREQUENCY_HZ = 50.0

# Power-factor sanity window for household appliances.
PF_MIN, PF_MAX = 0.5, 1.0
TS_FORMAT = "%Y-%m-%dT%H:%M:%S"


# ---------------------------------------------------------------------------
# Core electricity maths
# ---------------------------------------------------------------------------
def power_from_voltage_current(voltage_v: float, current_a: float,
                               power_factor: float) -> float:
    """Active power in watts: P = V * I * PF."""
    _validate_pf(power_factor)
    return voltage_v * current_a * power_factor


def current_from_power(power_w: float, voltage_v: float,
                       power_factor: float) -> float:
    """Current in amps: I = P / (V * PF)."""
    _validate_pf(power_factor)
    if voltage_v <= 0:
        raise ValueError("voltage_v must be positive")
    return power_w / (voltage_v * power_factor)


def energy_kwh(power_kw: float, hours: float) -> float:
    """Energy in kWh: E = P (kW) * time (h)."""
    if power_kw < 0:
        raise ValueError("power_kw cannot be negative")
    if hours < 0:
        raise ValueError("hours cannot be negative")
    return power_kw * hours


def cost(energy: float, tariff_per_kwh: float) -> float:
    """Electricity cost: Cost = Energy (kWh) * Tariff."""
    if tariff_per_kwh < 0:
        raise ValueError("tariff_per_kwh cannot be negative")
    return energy * tariff_per_kwh


def bill_estimate(daily_kwh: list[float], tariff_per_kwh: float) -> float:
    """Estimated bill for a list of daily consumption values."""
    return cost(sum(daily_kwh), tariff_per_kwh)


def _validate_pf(power_factor: float) -> None:
    if not PF_MIN <= power_factor <= PF_MAX:
        raise ValueError(f"power_factor must be within [{PF_MIN}, {PF_MAX}]")


def meter_reading(power_kw: float, hours: float, power_factor: float,
                  voltage: float, frequency: float, timestamp: datetime,
                  home_id: str, appliance_id: str) -> dict:
    """Build one per-appliance smart-meter reading row.

    Derives current from power via P = V*I*PF, computes interval energy and
    assigns a unique reading id - the row shape matches the capstone schema.
    """
    pf = round(power_factor, 2)
    voltage = round(voltage, 1)
    power_w = round(power_kw * 1000.0, 1)
    current = round(current_from_power(power_w, voltage, pf), 3)
    return {
        "reading_id": f"R-{uuid.uuid4().hex[:10]}",
        "home_id": home_id,
        "appliance_id": appliance_id,
        "timestamp": timestamp.strftime(TS_FORMAT),
        "voltage_v": voltage,
        "current_a": current,
        "power_w": power_w,
        "energy_kwh": round(energy_kwh(power_kw, hours), 6),
        "power_factor": pf,
        "frequency_hz": round(frequency, 2),
        "is_anomaly": 0,
    }


def parse_ts(value: str) -> datetime | None:
    """Normalise a timestamp string; returns None when unparseable."""
    try:
        return datetime.strptime(value, TS_FORMAT)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Preprocessing pipeline
# ---------------------------------------------------------------------------
def preprocess_readings(rows: list[dict]) -> dict:
    """Clean raw readings and return cleaned rows + a validation report.

    Handles, in order:
      1. timestamp normalisation (drop unparseable timestamps)
      2. sorting + de-duplication (same appliance + timestamp keeps the first)
      3. invalid values: negative power/energy, non-finite numbers
      4. power-factor window check (clamps to a sane 0.5..1.0)
      5. statistical outliers (3-sigma z-score on power per appliance)
    """
    report = {
        "received": len(rows),
        "dropped_invalid_timestamp": 0,
        "duplicates_removed": 0,
        "invalid_values_fixed": 0,
        "pf_clamped": 0,
        "outliers_flagged": 0,
        "kept": 0,
    }
    seen: set[tuple[str, str]] = set()

    # 1-2: normalise, sort, dedupe.
    parsed: list[tuple[datetime, dict]] = []
    for row in rows:
        ts = parse_ts(str(row.get("timestamp", "")))
        if ts is None:
            report["dropped_invalid_timestamp"] += 1
            continue
        parsed.append((ts, row))
    parsed.sort(key=lambda item: item[0])

    deduped: list[tuple[datetime, dict]] = []
    for ts, row in parsed:
        key = (str(row.get("appliance_id", "")), ts.strftime(TS_FORMAT))
        if key in seen:
            report["duplicates_removed"] += 1
            continue
        seen.add(key)
        deduped.append((ts, row))

    # 3-4: value sanitisation.
    cleaned: list[dict] = []
    by_app: dict[str, list[float]] = {}
    for ts, row in deduped:
        row = dict(row)
        try:
            power_w = float(row.get("power_w", 0.0))
            energy = float(row.get("energy_kwh", 0.0))
        except (TypeError, ValueError):
            report["invalid_values_fixed"] += 1
            continue
        if (not math.isfinite(power_w) or not math.isfinite(energy)
                or power_w < 0 or energy < 0):
            report["invalid_values_fixed"] += 1
            continue
        pf = float(row.get("power_factor", PF_MAX))
        if not math.isfinite(pf) or not PF_MIN <= pf <= PF_MAX:
            pf = min(max(pf if math.isfinite(pf) else PF_MAX, PF_MIN), PF_MAX)
            report["pf_clamped"] += 1
        row["power_w"] = power_w
        row["energy_kwh"] = energy
        row["power_factor"] = round(pf, 2)
        cleaned.append((ts, row))
        by_app.setdefault(str(row.get("appliance_id", "?")), []).append(power_w)

    # 5: statistical outlier flagging (3-sigma per appliance).
    means = {a: sum(v) / len(v) for a, v in by_app.items() if v}
    stds = {
        a: math.sqrt(
            sum((x - means[a]) ** 2 for x in v) / len(v)
        )
        for a, v in by_app.items() if v and len(v) > 2
    }
    for ts, row in cleaned:
        app = str(row.get("appliance_id", "?"))
        std = stds.get(app)
        if std and std > 0:
            z = (row["power_w"] - means[app]) / std
            if abs(z) > 3.0:
                row["is_anomaly"] = 1  # statistical outlier flag
                report["outliers_flagged"] += 1

    report["kept"] = len(cleaned)
    return {"rows": [r for _, r in cleaned], "report": report}


# ---------------------------------------------------------------------------
# Aggregations
# ---------------------------------------------------------------------------
def hourly_consumption(rows: list[dict]) -> list[dict]:
    """Aggregate cleaned rows into hourly kWh buckets."""
    buckets: dict[str, float] = {}
    for row in rows:
        ts = parse_ts(str(row["timestamp"]))
        if ts is None:
            continue
        key = ts.replace(minute=0, second=0).strftime(TS_FORMAT)
        buckets[key] = buckets.get(key, 0.0) + float(row["energy_kwh"])
    return [
        {"timestamp": k, "kwh": round(v, 4)}
        for k, v in sorted(buckets.items())
    ]


def daily_consumption(rows: list[dict]) -> list[dict]:
    """Aggregate cleaned rows into daily kWh buckets."""
    buckets: dict[str, float] = {}
    for row in rows:
        ts = parse_ts(str(row["timestamp"]))
        if ts is None:
            continue
        key = ts.strftime("%Y-%m-%d")
        buckets[key] = buckets.get(key, 0.0) + float(row["energy_kwh"])
    return [
        {"date": k, "kwh": round(v, 4)} for k, v in sorted(buckets.items())
    ]


def weekly_consumption(rows: list[dict]) -> list[dict]:
    """Aggregate cleaned rows into ISO-week kWh buckets."""
    buckets: dict[str, float] = {}
    for row in rows:
        ts = parse_ts(str(row["timestamp"]))
        if ts is None:
            continue
        year, week, _ = ts.isocalendar()
        key = f"{year}-W{week:02d}"
        buckets[key] = buckets.get(key, 0.0) + float(row["energy_kwh"])
    return [
        {"week": k, "kwh": round(v, 4)} for k, v in sorted(buckets.items())
    ]


def appliance_consumption(rows: list[dict]) -> list[dict]:
    """Aggregate cleaned rows into per-appliance kWh totals (descending)."""
    totals: dict[str, float] = {}
    for row in rows:
        app = str(row["appliance_id"])
        totals[app] = totals.get(app, 0.0) + float(row["energy_kwh"])
    return [
        {"appliance_id": a, "kwh": round(v, 4)}
        for a, v in sorted(totals.items(), key=lambda kv: -kv[1])
    ]


def peak_hour_analysis(rows: list[dict]) -> dict:
    """Find the household peak hour and its load profile."""
    hourly = hourly_consumption(rows)
    if not hourly:
        return {"peak_hour": None, "peak_kwh": 0.0, "avg_kwh": 0.0,
                "min_kwh": 0.0, "profile": []}
    profile = [{"hour": int(h["timestamp"][11:13]), "kwh": h["kwh"]}
               for h in hourly]
    peak = max(profile, key=lambda p: p["kwh"])
    values = [p["kwh"] for p in profile]
    return {
        "peak_hour": peak["hour"],
        "peak_kwh": round(peak["kwh"], 4),
        "avg_kwh": round(sum(values) / len(values), 4),
        "min_kwh": round(min(values), 4),
        "profile": profile,
    }


APPLIANCE_NAMES = {
    "ac": "AC", "refrigerator": "Refrigerator", "tv": "TV",
    "washing-machine": "Washing Machine", "water-heater": "Water Heater",
    "lights": "Lights", "computer": "Computer", "microwave": "Microwave",
    "fan": "Fan",
}


def appliance_peak_contribution(rows: list[dict], peak_hour: int) -> list[dict]:
    """Each appliance's share (%) of consumption during the peak hour."""
    totals: dict[str, float] = {}
    for row in rows:
        ts = parse_ts(str(row["timestamp"]))
        if ts is None or ts.hour != peak_hour:
            continue
        app = str(row["appliance_id"])
        totals[app] = totals.get(app, 0.0) + float(row["energy_kwh"])
    grand = sum(totals.values())
    if grand <= 0:
        return []
    contributions = [
        {
            "appliance_id": app,
            "name": APPLIANCE_NAMES.get(app, app.title()),
            "kwh": round(v, 4),
            "share_pct": round(100.0 * v / grand, 1),
        }
        for app, v in totals.items()
    ]
    contributions.sort(key=lambda c: -c["share_pct"])
    return contributions


def window_since(hours: int, now: datetime | None = None) -> str:
    now = now or datetime.now()
    return (now - timedelta(hours=hours)).strftime(TS_FORMAT)


def window_days(days: int, now: datetime | None = None) -> str:
    now = now or datetime.now()
    return (now - timedelta(days=days)).strftime(TS_FORMAT)


