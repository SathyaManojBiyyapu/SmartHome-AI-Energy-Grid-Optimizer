"""Live smart-meter ticker: real-time readings for the running appliances.

Every ``LIVE_METER_TICK_SECONDS`` (default 15 s) the ticker asks
``live_control`` which appliances are switched on, samples their instantaneous
draw through the same P = V*I*PF physics used everywhere else, converts it to
interval energy (kW x hours) and persists one reading per running appliance.
Today's daily aggregate is topped up in the same pass, so the dashboard,
history and analytics pages *grow in real time* while the demo runs instead of
only replaying seeded history.

The thread is started by ``main.py``'s lifespan hook and can be paused/resumed
through ``POST /api/capstone/live/stop|start``. Set ``LIVE_METER_TICK_SECONDS=0``
to disable it entirely (used by the test suite).
"""

from __future__ import annotations

import os
import threading
import time
from datetime import datetime

import demo
import energy
import live_control
import store

TICK_SECONDS = int(os.getenv("LIVE_METER_TICK_SECONDS", "15"))
HOURS_PER_TICK = TICK_SECONDS / 3600.0

_lock = threading.Lock()
_stop = threading.Event()
_thread: threading.Thread | None = None
_state: dict = {
    "running": False,
    "ticks": 0,
    "readings_written": 0,
    "kwh_written": 0.0,
    "last_tick": None,
    "started_at": None,
    "last_error": None,
    "tick_seconds": TICK_SECONDS,
}


def tick_once(now: datetime | None = None) -> dict:
    """Persist one live sample for every appliance that is switched on.

    Returns a small report (also used directly by the unit tests).
    """
    now = now or datetime.now()
    snap = live_control.snapshot()
    voltage = float(snap["totals"]["voltage_v"])
    running = [a for a in snap["appliances"] if a["on"]]

    rows = [
        energy.meter_reading(
            power_kw=a["watts"] / 1000.0,
            hours=HOURS_PER_TICK,
            power_factor=a["power_factor"],
            voltage=voltage,
            frequency=50.0 + (0.04 if a["power_factor"] >= 0.9 else -0.03),
            timestamp=now,
            home_id=demo.DEMO_HOME_ID,
            appliance_id=a["appliance_id"],
        )
        for a in running
    ]
    written = store.insert_appliance_readings(rows) if rows else 0
    kwh = round(sum(r["energy_kwh"] for r in rows), 6)

    # Top up today's aggregate so /energy/daily and History stay consistent.
    if written:
        day = now.strftime("%Y-%m-%d")
        today = next(
            (dict(r) for r in store.fetch_daily_energy(
                demo.DEMO_HOME_ID, since_date=day) if dict(r)["date"] == day),
            None,
        )
        if today is None:
            store.upsert_daily_energy(demo.DEMO_HOME_ID, day, kwh,
                                      energy.cost(kwh, 8.0), kwh, now.hour)
        else:
            store.upsert_daily_energy(
                demo.DEMO_HOME_ID, day,
                float(today["total_kwh"]) + kwh,
                float(today["estimated_cost"]) + energy.cost(kwh, 8.0),
                max(float(today["peak_kwh"]), kwh),
                today["peak_hour"] if float(today["peak_kwh"]) >= kwh
                else now.hour,
            )

    with _lock:
        _state["ticks"] += 1
        _state["readings_written"] += written
        _state["kwh_written"] = round(_state["kwh_written"] + kwh, 6)
        _state["last_tick"] = now.strftime(energy.TS_FORMAT)

    return {
        "timestamp": now.strftime(energy.TS_FORMAT),
        "appliances": [a["appliance_id"] for a in running],
        "readings_written": written,
        "kwh_added": kwh,
        "voltage_v": voltage,
        "total_kw": snap["totals"]["total_kw"],
    }


def _loop() -> None:
    while not _stop.is_set():
        try:
            tick_once()
            with _lock:
                _state["last_error"] = None
        except Exception as exc:                     # never kill the ticker
            with _lock:
                _state["last_error"] = f"{type(exc).__name__}: {exc}"
        _stop.wait(TICK_SECONDS)


def start() -> dict:
    """Start the ticker thread (no-op when already running or disabled)."""
    global _thread
    if TICK_SECONDS <= 0:
        return status()
    if _thread is not None and _thread.is_alive():
        return status()
    _stop.clear()
    _thread = threading.Thread(target=_loop, daemon=True, name="live-meter")
    _thread.start()
    with _lock:
        _state["running"] = True
        _state["started_at"] = datetime.now().strftime(energy.TS_FORMAT)
    return status()


def stop() -> dict:
    """Pause the ticker thread."""
    _stop.set()
    with _lock:
        _state["running"] = False
    return status()


def status() -> dict:
    with _lock:
        return {
            "running": _state["running"],
            "tick_seconds": _state["tick_seconds"],
            "ticks": _state["ticks"],
            "readings_written": _state["readings_written"],
            "kwh_written": _state["kwh_written"],
            "last_tick": _state["last_tick"],
            "started_at": _state["started_at"],
            "last_error": _state["last_error"],
        }
