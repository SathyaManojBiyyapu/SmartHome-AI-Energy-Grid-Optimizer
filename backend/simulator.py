"""Realistic smart-meter data generator with controllable home appliances.

Simulates one home fitted with:
  - variable base consumption (morning and evening peaks)
  - 7 controllable appliances (AC units, EV charger, water heater, ...)
  - rooftop solar (bell curve across daylight hours)
  - a 10 kWh home battery (charges on solar surplus, discharges on demand)
  - grid import/export as the balancing term
  - a voltage stabilizer (voltage, current, frequency, load %)

On startup the simulator seeds ~7 days of 15-minute history so charts and the
ML model have data, then a background thread appends a fresh reading every
5 seconds.

Auto mode (default ON) turns non-essential appliances OFF when the home load
is high and restores them when load drops or solar is being exported, so the
appliance states follow the load in real time.
"""

import math
import random
import threading
from datetime import datetime, timedelta

from database import (
    count_readings,
    get_db,
    insert_reading,
    insert_stabilizer,
    prune_older_than,
)

BATTERY_CAPACITY_KWH = 10.0
SOLAR_PEAK_KW = 4.6
CHARGE_RATE_KW = 2.8
DISCHARGE_RATE_KW = 2.2
LIVE_INTERVAL_SECONDS = 5
SEED_INTERVAL_MINUTES = 15
SEED_DAYS = 7
MIN_BATTERY_FRACTION = 0.15

STABILIZER_RATING_KVA = 8.0
SHED_AT_KW = 5.4           # auto mode sheds non-essential appliances above this
RESTORE_AT_KW = 2.6        # auto mode restores them below this
EXPORT_RESTORE_KW = 2.0    # restore an appliance when exporting this much solar

# --- Appliances ----------------------------------------------------------
# windows: hours-of-day windows during which the appliance is scheduled on.
# None means "manual control only" (stays off unless the user or auto mode
# switches it on).
APPLIANCES = [
    {"id": "refrigerator", "name": "Refrigerator", "power_kw": 0.5,
     "essential": True, "windows": None},
    {"id": "living-ac", "name": "Living Room AC", "power_kw": 1.8,
     "essential": False, "windows": [(12, 21)]},
    {"id": "bedroom-ac", "name": "Bedroom AC", "power_kw": 1.4,
     "essential": False, "windows": [(22, 7)]},
    {"id": "water-heater", "name": "Water Heater", "power_kw": 2.0,
     "essential": False, "windows": [(6, 9), (19, 21)]},
    {"id": "ev-charger", "name": "EV Charger", "power_kw": 2.4,
     "essential": False, "windows": [(23, 5)]},
    {"id": "washing-machine", "name": "Washing Machine", "power_kw": 1.5,
     "essential": False, "windows": None},
    {"id": "water-pump", "name": "Water Pump", "power_kw": 1.1,
     "essential": False, "windows": [(6, 7)]},
]

_state_lock = threading.Lock()
_battery_kwh = BATTERY_CAPACITY_KWH * 0.5
_stop_event = threading.Event()
_thread: threading.Thread | None = None

_appliance_state: dict[str, bool] = {a["id"]: False for a in APPLIANCES}
_shed_by_auto: set[str] = set()   # appliances that auto mode turned off
_user_override: set[str] = set()  # appliances the user switched manually
_auto_enabled = True


# --- Time & appliance helpers -------------------------------------------
def _hour_of(ts: datetime) -> float:
    return ts.hour + ts.minute / 60.0


def _in_window(hour: float, windows) -> bool:
    if windows is None:
        return False
    for lo, hi in windows:
        if lo <= hi:
            if lo <= hour < hi:
                return True
        elif hour >= lo or hour < hi:  # window wraps past midnight
            return True
    return False


def _cooling_factor(app_id: str, hour: float) -> float:
    """ACs work harder in the hot middle of the day."""
    if app_id not in ("living-ac", "bedroom-ac"):
        return 1.0
    day = (hour - 8.0) / 14.0
    return 0.55 + 0.45 * math.sin(math.pi * max(0.0, min(1.0, day)))


def baseline_load_kw(hour: float) -> float:
    """Home infrastructure consumption curve (kW) by hour of day."""
    if 0 <= hour < 5:
        return 0.55 + hour * 0.06                       # deep night
    if 5 <= hour < 8:
        return 0.90 + (hour - 5.0) * 0.80               # morning ramp
    if 8 <= hour < 12:
        return 2.60 + math.sin((hour - 8.0) / 4.0 * math.pi) * 0.40
    if 12 <= hour < 16:
        return 1.70 + (hour - 12.0) * 0.15              # midday lull
    if 16 <= hour < 22:
        return 1.60 + (hour - 16.0) * 0.55              # evening ramp
    return 4.90 - (hour - 22.0) * 1.70                  # wind-down


def solar_kw(hour: float, rng: random.Random) -> float:
    """Rooftop solar output: bell-shaped across daylight, 0 at night."""
    if hour < 5.5 or hour > 19.5:
        return 0.0
    day_fraction = (hour - 5.5) / 14.0                  # 0 -> 1 across the day
    base = SOLAR_PEAK_KW * math.sin(math.pi * day_fraction) ** 1.4
    clouds = 1.0 - 0.35 * rng.random()
    return max(0.0, base * clouds)


def step_battery(battery_kwh: float, load: float, solar: float):
    """Apply one time step.

    Returns (battery_kwh_updated, battery_flow_kw, grid_kw).
    Positive battery_flow = charging, negative = discharging.
    Positive grid = importing, negative = exporting.
    """
    surplus = solar - load
    flow = 0.0

    if surplus > 0 and battery_kwh < BATTERY_CAPACITY_KWH:
        flow = min(surplus, CHARGE_RATE_KW, BATTERY_CAPACITY_KWH - battery_kwh)
        battery_kwh += flow
    elif surplus < 0 and battery_kwh > MIN_BATTERY_FRACTION * BATTERY_CAPACITY_KWH:
        flow = -min(
            -surplus,
            DISCHARGE_RATE_KW,
            battery_kwh - MIN_BATTERY_FRACTION * BATTERY_CAPACITY_KWH,
        )
        battery_kwh += flow

    grid = load - solar + flow
    return battery_kwh, flow, grid


def _fmt(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M:%S")


# --- Load & appliances ---------------------------------------------------
def appliance_load_kw(hour: float) -> float:
    """Sum of the power of appliances currently switched on."""
    total = 0.0
    for app in APPLIANCES:
        if _appliance_state.get(app["id"]):
            total += app["power_kw"] * _cooling_factor(app["id"], hour)
    return total


def current_load_kw(hour: float) -> float:
    """Infrastructure load + appliance load (no noise)."""
    return max(0.2, 0.6 * baseline_load_kw(hour) + appliance_load_kw(hour))


def make_load(hour: float, rng: random.Random) -> float:
    """Final consumption for this tick, with a little household noise."""
    return max(0.2, current_load_kw(hour) + rng.uniform(-0.15, 0.15))


def scheduled_on(app: dict, hour: float) -> bool:
    if app["essential"]:
        return True
    return _in_window(hour, app.get("windows"))


def _apply_schedule(ts: datetime) -> None:
    """Follow each appliance's daily schedule, respecting user overrides."""
    hour = _hour_of(ts)
    for app in APPLIANCES:
        if app["essential"]:
            _appliance_state[app["id"]] = True
        elif app["id"] in _user_override:
            continue  # user has manual control of this one
        else:
            _appliance_state[app["id"]] = scheduled_on(app, hour)


def _auto_manage(ts: datetime) -> None:
    """Shed non-essential appliances while load is high, restore when low."""
    global _shed_by_auto
    hour = _hour_of(ts)
    total = current_load_kw(hour)

    if total > SHED_AT_KW:
        for app in sorted(
            (a for a in APPLIANCES if not a["essential"]),
            key=lambda a: a["power_kw"],
            reverse=True,
        ):
            if _appliance_state.get(app["id"]):
                _appliance_state[app["id"]] = False
                _shed_by_auto.add(app["id"])
                if current_load_kw(hour) <= SHED_AT_KW - 0.8:
                    break
    elif total < RESTORE_AT_KW:
        for app_id in list(_shed_by_auto):
            _appliance_state[app_id] = True
            _shed_by_auto.discard(app_id)
            if current_load_kw(hour) >= RESTORE_AT_KW + 0.5:
                break


# --- Stabilizer ----------------------------------------------------------
def stabilizer_reading(load_kw: float, rng: random.Random) -> dict:
    """Build a realistic stabilizer reading for the current load."""
    voltage_v = 240.0 - load_kw * 2.0 + rng.uniform(-1.2, 1.2)
    voltage_v = max(198.0, min(248.0, voltage_v))
    frequency_hz = 50.0 + rng.uniform(-0.12, 0.12)
    current_a = round(load_kw * 1000.0 / voltage_v, 2) if voltage_v > 0 else 0.0
    load_pct = round(min(120.0, load_kw / STABILIZER_RATING_KVA * 100.0), 1)
    status = "NORMAL" if load_pct < 75 else ("HIGH LOAD" if load_pct < 95 else "OVERLOAD")
    return {
        "voltage_v": round(voltage_v, 1),
        "current_a": current_a,
        "frequency_hz": round(frequency_hz, 2),
        "load_pct": load_pct,
        "status": status,
    }


def backfill_stabilizer(hours: int = 48) -> None:
    """Fill stabilizer history for recent readings that lack one."""
    cutoff = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S")
    with get_db() as conn:
        rows = conn.execute(
            "SELECT r.timestamp, r.power_kw FROM readings r"
            " LEFT JOIN stabilizer_readings s ON s.timestamp = r.timestamp"
            " WHERE r.timestamp >= ? AND s.timestamp IS NULL",
            (cutoff,),
        ).fetchall()
    for r in rows:
        stab = stabilizer_reading(r["power_kw"], random.Random(r["timestamp"]))
        insert_stabilizer(r["timestamp"], **stab)


def seed_history() -> None:
    """Generate SEED_DAYS of 15-minute history so charts and ML have data."""
    if count_readings() > 0:
        return
    rng = random.Random(42)
    battery_kwh = BATTERY_CAPACITY_KWH * 0.5
    now = datetime.now().replace(second=0, microsecond=0)
    start = now - timedelta(days=SEED_DAYS)
    steps = int(SEED_DAYS * 24 * 60 / SEED_INTERVAL_MINUTES)
    for i in range(steps):
        ts = start + timedelta(minutes=i * SEED_INTERVAL_MINUTES)
        hour = _hour_of(ts)
        for app in APPLIANCES:
            _appliance_state[app["id"]] = scheduled_on(app, hour)
        load = make_load(hour, rng)
        solar = solar_kw(hour, rng)
        battery_kwh, flow, grid = step_battery(battery_kwh, load, solar)
        insert_reading(
            _fmt(ts),
            round(load, 3),
            round(solar, 3),
            round(battery_kwh / BATTERY_CAPACITY_KWH * 100.0, 1),
            round(flow, 3),
            round(grid, 3),
        )
        stab = stabilizer_reading(load, rng)
        insert_stabilizer(_fmt(ts), **stab)
    # --- Live readings & controls -------------------------------------------
def load_live_battery() -> None:
    """Initialise the in-memory battery state from the last stored reading."""
    global _battery_kwh
    with get_db() as conn:
        row = conn.execute(
            "SELECT battery_pct FROM readings ORDER BY id DESC LIMIT 1"
        ).fetchone()
    if row is not None:
        _battery_kwh = row["battery_pct"] / 100.0 * BATTERY_CAPACITY_KWH


def make_reading(rng: random.Random | None = None) -> dict:
    """Build one realistic current reading and advance battery + appliances."""
    global _battery_kwh
    rng = rng or random.Random()
    ts = datetime.now().replace(microsecond=0)
    hour = _hour_of(ts)

    if _auto_enabled:
        _apply_schedule(ts)
        _auto_manage(ts)

    load = make_load(hour, rng)
    solar = solar_kw(hour, rng)

    with _state_lock:
        _battery_kwh, flow, grid = step_battery(_battery_kwh, load, solar)

    # When solar is being exported and the battery is full, use the free
    # solar to power one appliance that auto mode had shed earlier.
    if _auto_enabled and grid < -EXPORT_RESTORE_KW and \
            _battery_kwh >= BATTERY_CAPACITY_KWH * 0.96 and _shed_by_auto:
        app_id = next(iter(_shed_by_auto))
        _appliance_state[app_id] = True
        _shed_by_auto.discard(app_id)

    stab = stabilizer_reading(load, rng)
    return {
        "timestamp": _fmt(ts),
        "power_kw": round(load, 3),
        "solar_kw": round(solar, 3),
        "battery_pct": round(_battery_kwh / BATTERY_CAPACITY_KWH * 100.0, 1),
        "battery_flow_kw": round(flow, 3),
        "grid_kw": round(grid, 3),
        **stab,
    }


def get_latest() -> dict | None:
    """Return the most recent stored reading (or None if the DB is empty)."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM readings ORDER BY id DESC LIMIT 1"
        ).fetchone()
    if row is None:
        return None
    return {
        "timestamp": row["timestamp"],
        "power_kw": row["power_kw"],
        "solar_kw": row["solar_kw"],
        "battery_pct": row["battery_pct"],
        "battery_flow_kw": row["battery_flow_kw"],
        "grid_kw": row["grid_kw"],
    }


def get_latest_stabilizer() -> dict | None:
    """Return the most recent stabilizer reading (or None if empty)."""
    from database import fetch_stabilizer_latest

    row = fetch_stabilizer_latest()
    if row is None:
        return None
    return dict(row)


def get_appliances() -> list[dict]:
    """Return the current state of every appliance."""
    hour = _hour_of(datetime.now())
    return [
        {
            "id": a["id"],
            "name": a["name"],
            "power_kw": round(a["power_kw"] * _cooling_factor(a["id"], hour), 2),
            "on": bool(_appliance_state.get(a["id"])),
            "essential": bool(a["essential"]),
        }
        for a in APPLIANCES
    ]


def toggle_appliance(app_id: str) -> dict | None:
    """Flip one appliance's state; returns it, or None if unknown."""
    app = next((a for a in APPLIANCES if a["id"] == app_id), None)
    if app is None:
        return None
    _appliance_state[app_id] = not _appliance_state.get(app_id, False)
    _shed_by_auto.discard(app_id)
    _user_override.add(app_id)  # user manually controls this one now
    return next(a for a in get_appliances() if a["id"] == app_id)


def get_auto() -> bool:
    return _auto_enabled


def set_auto(enabled: bool) -> None:
    global _auto_enabled
    _auto_enabled = bool(enabled)
    _shed_by_auto.clear()
    if enabled:
        _user_override.clear()  # put every appliance back on its schedule


def _live_loop() -> None:
    """Background loop: append readings every LIVE_INTERVAL_SECONDS."""
    while not _stop_event.is_set():
        try:
            r = make_reading()
            insert_reading(
                r["timestamp"], r["power_kw"], r["solar_kw"], r["battery_pct"],
                r["battery_flow_kw"], r["grid_kw"],
            )
            insert_stabilizer(
                r["timestamp"], r["voltage_v"], r["current_a"],
                r["frequency_hz"], r["load_pct"], r["status"],
            )
            prune_older_than(7)
        except Exception:
            pass
        _stop_event.wait(LIVE_INTERVAL_SECONDS)


def start_simulator() -> None:
    """Start the background data-generation thread."""
    global _thread, _stop_event
    if _thread is not None and _thread.is_alive():
        return
    load_live_battery()
    _apply_schedule(datetime.now().replace(second=0, microsecond=0))
    _stop_event = threading.Event()
    _thread = threading.Thread(target=_live_loop, daemon=True, name="simulator")
    _thread.start()


def stop_simulator() -> None:
    """Signal the background thread to stop."""
    _stop_event.set()