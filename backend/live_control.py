"""Live appliance control simulator (ON/OFF switches + voltage response).

Provides the backend for the "Live Control" page: every appliance can be
switched on/off, and the house voltage/current responds with real physics:

  * each ON appliance draws a randomised load inside its ``kw_range``
  * house voltage sags with total load:  V = 230 - 16 * (load_kW / 8 kW)
    (±1.2 V jitter, clamped) - so switching on the AC or water heater makes
    the voltage graph dip, switching them off lets it recover
  * per-appliance current follows I = P / (V * PF) with PF in 0.85-0.97
  * a rolling history buffer (90 samples) feeds the live chart

State is in-memory and thread-safe; it resets when the server restarts.
"""

from __future__ import annotations

import random
import threading
from collections import deque
from datetime import datetime

import demo

NOMINAL_V = 230.0
MAX_DROP_V = 16.0        # voltage sag at ~8 kW whole-house load
FULL_LOAD_KW = 8.0       # reference load for the sag model
V_JITTER = 1.2
PF_LO, PF_HI = 0.85, 0.97
HISTORY_LIMIT = 90

# Realistic boot state: fridge + fan running, everything else off.
DEFAULT_ON = {"refrigerator", "fan"}

_lock = threading.Lock()
_rng = random.Random()
_states: dict[str, bool] = {}
_history: deque = deque(maxlen=HISTORY_LIMIT)


def _catalog_by_id() -> dict[str, dict]:
    return {a["appliance_id"]: a for a in demo.APPLIANCE_CATALOG}


def _ensure_states() -> None:
    if not _states:
        for app in demo.APPLIANCE_CATALOG:
            _states[app["appliance_id"]] = app["appliance_id"] in DEFAULT_ON


def _voltage_status(v: float) -> str:
    if v >= 226.0:
        return "NORMAL"
    if v >= 219.0:
        return "VOLTAGE SAG"
    return "LOW VOLTAGE"


def _sample_locked() -> dict:
    """One instantaneous whole-house sample (call with the lock held)."""
    catalog = _catalog_by_id()
    now = datetime.now()

    total_kw = 0.0
    appliances: list[dict] = []
    for app in demo.APPLIANCE_CATALOG:
        aid = app["appliance_id"]
        on = _states.get(aid, False)
        lo, hi = app["kw_range"]
        kw = _rng.uniform(lo, hi) if on else 0.0
        pf = round(_rng.uniform(PF_LO, PF_HI), 2)
        appliances.append({
            "appliance_id": aid,
            "name": app["name"],
            "category": app["category"],
            "rated_power_w": int(round(app["rated_power"] * 1000)),
            "on": on,
            "watts": round(kw * 1000, 1),
            "power_factor": pf,
            "current_a": 0.0,  # filled after voltage is known
        })
        total_kw += kw

    # Physics: voltage sags with load, current = P / (V * PF).
    sag = MAX_DROP_V * min(1.0, total_kw / FULL_LOAD_KW)
    voltage = max(200.0, min(235.0,
                             NOMINAL_V - sag + _rng.uniform(-V_JITTER, V_JITTER)))
    for a in appliances:
        if a["on"]:
            a["current_a"] = round(a["watts"] / (voltage * a["power_factor"]), 3)

    total_a = round(sum(a["current_a"] for a in appliances), 2)
    sample = {
        "timestamp": now.strftime("%H:%M:%S"),
        "ts": now.isoformat(timespec="seconds"),
        "voltage_v": round(voltage, 1),
        "total_kw": round(total_kw, 3),
        "total_a": total_a,
    }
    _history.append(sample)
    return {
        "appliances": appliances,
        "totals": {
            "total_kw": sample["total_kw"],
            "total_a": total_a,
            "voltage_v": sample["voltage_v"],
            "status": _voltage_status(voltage),
            "on_count": sum(1 for a in appliances if a["on"]),
        },
        "history": list(_history),
    }


def snapshot() -> dict:
    """Current switch states + a fresh live sample appended to history."""
    with _lock:
        _ensure_states()
        return _sample_locked()


def toggle(appliance_id: str) -> dict:
    """Flip one appliance and return the post-toggle live sample."""
    with _lock:
        _ensure_states()
        catalog = _catalog_by_id()
        if appliance_id not in catalog:
            raise KeyError(
                f"unknown appliance '{appliance_id}'; "
                f"valid ids: {sorted(catalog)}")
        _states[appliance_id] = not _states.get(appliance_id, False)
        return _sample_locked()


def reset() -> dict:
    """Restore the default switch state (fridge + fan on, rest off)."""
    with _lock:
        _states.clear()
        _ensure_states()
        return _sample_locked()


def is_on(appliance_id: str) -> bool:
    """Current switch state for one appliance (False if unknown)."""
    with _lock:
        _ensure_states()
        return bool(_states.get(appliance_id, False))
