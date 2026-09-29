"""First-run / stale-data bootstrap for the capstone demo home.

Guarantees the dashboard has real, current data the moment the backend starts,
even on a fresh clone (empty SQLite file) or after the machine has been idle
for days. Without this the analytics pages legitimately return zeros, because
every number is derived from stored readings.

Steps (all idempotent, all data-derived - the same physics/AI modules the API
endpoints use):

1. the demo home, appliance catalogue and demo user exist
2. appliance readings reach "now":
   * no history at all  -> seed ``days`` of realistic behaviour (with the
     controlled anomalies the detector is expected to find)
   * history too old    -> generate the missing window with fresh smart-meter
     readings so "today" and the hourly/daily charts are populated
3. daily aggregates, hourly grid history, anomaly detection, a 24 h forecast
   and the optimisation recommendations are (re)generated, so the Dashboard,
   AI Insights and Forecast pages render content on the very first request

Returns a small report (handy for the startup log and for /health).
"""

from __future__ import annotations

from datetime import datetime

import anomaly
import demo
import energy
import forecast_ai
import grid
import store

# Stored appliance data older than this is refreshed on startup.
DEFAULT_MAX_AGE_HOURS = 3.0
DEFAULT_DAYS = demo.SEED_DAYS
# The forecast model needs at least this many hourly points; a home with less
# usable history is re-seeded from scratch instead of gap-filling.
MIN_HOURLY_POINTS = forecast_ai.MIN_TRAIN_POINTS


def _tables_present() -> bool:
    """True when every capstone collection exists (schema is initialised)."""
    try:
        store.db_stats()
        return True
    except Exception:
        return False


def _hourly_points(home_id: str) -> int:
    """How many hourly buckets of history the home currently has (30 days)."""
    rows = [dict(r) for r in store.fetch_appliance_readings(
        home_id, since=energy.window_days(30))]
    return len(energy.hourly_consumption(rows))


def ensure_demo_ready(home_id: str = demo.DEMO_HOME_ID,
                      days: int = DEFAULT_DAYS,
                      max_age_hours: float = DEFAULT_MAX_AGE_HOURS,
                      refresh_ai: bool = True) -> dict:
    """Make sure the demo home has current readings and AI artifacts.

    Safe to call on every startup: it only writes when data is missing, too
    short for the model, or older than ``max_age_hours`` - and when the AI
    result tables are empty.
    """
    report: dict = {
        "home_id": home_id,
        "action": "fresh",
        "gap_hours": 0.0,
        "readings_inserted": 0,
    }

    if not _tables_present():
        return {**report, "action": "skipped", "reason": "schema not ready"}

    # 1. Home + appliance catalogue (idempotent).
    demo.ensure_catalog(home_id)

    # 2. How current / complete is the stored per-appliance history?
    latest = store.latest_appliance_reading_ts(home_id)
    latest_dt = energy.parse_ts(latest) if latest else None
    now = datetime.now()
    needs_data = True

    if latest_dt is None or _hourly_points(home_id) < MIN_HOURLY_POINTS:
        # Cold start (or barely any history): deterministic behavioural seed,
        # which also injects the controlled anomalies the detector must find.
        removed = store.delete_appliance_readings(home_id)
        seeded = demo.seed_demo(home_id, days)
        report.update(
            action="seeded",
            days=days,
            readings_removed=removed,
            readings_inserted=seeded["readings_inserted"],
            preprocessing=seeded["preprocessing"],
        )
    else:
        gap_hours = max(0.0, (now - latest_dt).total_seconds() / 3600.0)
        report["gap_hours"] = round(gap_hours, 2)
        if gap_hours <= max_age_hours:
            needs_data = False
        else:
            # Fill only the missing window (never duplicates existing rows).
            hours = int(min(gap_hours + 1.0, days * 24))
            removed = store.delete_appliance_readings(home_id, since=latest)
            filled = demo.simulate_smart_meter(home_id, hours)
            report.update(
                action="gap_filled",
                hours_filled=hours,
                readings_removed=removed,
                readings_inserted=filled["readings_inserted"],
            )

    # 3. Regenerate the AI layer when the data moved (or is missing).
    ai_ready = (
        store.count_forecasts(home_id) > 0
        and store.count_anomalies(home_id) > 0
        and len(store.fetch_recommendations(home_id, limit=1)) > 0
    )
    if refresh_ai and (needs_data or not ai_ready):
        report.update(_refresh_ai(home_id))
    return report


def _refresh_ai(home_id: str) -> dict:
    """Rebuild grid history, anomalies, forecast and recommendations."""
    out: dict = {}
    grid.simulate_history(7)
    out["grid_history_hours"] = 168

    try:
        out["anomalies"] = anomaly.detect_all(home_id)["total_anomalies"]
    except Exception as exc:                      # pragma: no cover - defensive
        out["anomaly_error"] = f"{type(exc).__name__}: {exc}"

    try:
        fc = forecast_ai.run_forecast(home_id, 24)
        if fc.get("ok"):
            out["forecast_metrics"] = fc["metrics"]
            out["forecast_confidence"] = fc["confidence"]
        else:
            out["forecast_skipped"] = fc.get("error", "insufficient history")
    except Exception as exc:                      # pragma: no cover - defensive
        out["forecast_error"] = f"{type(exc).__name__}: {exc}"

    try:
        # Imported lazily: capstone_api owns the optimisation rules and imports
        # this module's siblings, so keeping it local avoids import cycles.
        import capstone_api

        out["recommendations"] = capstone_api.generate_recommendations(home_id)["count"]
    except Exception as exc:                      # pragma: no cover - defensive
        out["recommendation_error"] = f"{type(exc).__name__}: {exc}"
    return out
