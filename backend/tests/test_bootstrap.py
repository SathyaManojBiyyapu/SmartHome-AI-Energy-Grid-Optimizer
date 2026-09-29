"""Tests for the first-run / stale-data bootstrap of the capstone demo home.

Guarantees the promise the README makes: a fresh checkout plus
``uvicorn main:app`` yields a dashboard full of real, current numbers.
"""

from datetime import datetime, timedelta

import bootstrap
import demo
import energy
import grid
import store

STALE_HOME = "HOME-STALE"


def _seed_one_stale_reading(home_id: str, hours_behind: float = 48.0) -> str:
    """Store a single, old appliance reading so the home looks 'stale'."""
    demo.ensure_catalog(home_id)
    ts = datetime.now() - timedelta(hours=hours_behind)
    # give the home enough history that a gap-fill (not a full re-seed) applies
    rows = []
    for hour in range(30 * 24):
        point = ts - timedelta(hours=hour)
        rows.append(energy.meter_reading(
            power_kw=0.9, hours=1.0, power_factor=0.92, voltage=230.0,
            frequency=50.0, timestamp=point, home_id=home_id,
            appliance_id="ac",
        ))
    store.insert_appliance_readings(rows)
    return ts.strftime(energy.TS_FORMAT)


def test_bootstrap_cold_start_seeds_full_history():
    """An empty home gets a full, analysable history + the whole AI layer."""
    report = bootstrap.ensure_demo_ready("HOME-COLD", days=30)
    assert report["action"] == "seeded"
    assert report["readings_inserted"] > 1000
    # Daily aggregates + grid history + AI artifacts exist.
    assert len(store.fetch_daily_energy("HOME-COLD")) >= 25
    assert store.count_forecasts("HOME-COLD") >= 1
    assert store.count_anomalies("HOME-COLD") > 0
    assert len(store.fetch_recommendations("HOME-COLD")) >= 3
    assert report["forecast_metrics"]["mae"] is not None


def test_bootstrap_is_idempotent_when_data_is_current():
    """Running it twice must not duplicate or rewrite anything."""
    bootstrap.ensure_demo_ready("HOME-COLD", days=30)
    before = store.count_appliance_readings("HOME-COLD")
    second = bootstrap.ensure_demo_ready("HOME-COLD", days=30)
    assert second["action"] == "fresh"
    assert store.count_appliance_readings("HOME-COLD") == before


def test_bootstrap_gap_fills_stale_history():
    """History that stops days ago is extended up to 'now' without duplicates."""
    stale_ts = _seed_one_stale_reading(STALE_HOME, hours_behind=48)
    before = store.count_appliance_readings(STALE_HOME)
    report = bootstrap.ensure_demo_ready(STALE_HOME, days=30, max_age_hours=3.0)

    assert report["action"] == "gap_filled"
    assert report["gap_hours"] > 40
    assert report["hours_filled"] >= 49

    latest = store.latest_appliance_reading_ts(STALE_HOME)
    assert latest is not None and latest > stale_ts
    assert store.count_appliance_readings(STALE_HOME) > before
    # No junk: every stored reading carries valid physics fields.
    for row in store.fetch_appliance_readings(STALE_HOME)[-50:]:
        assert row["power_w"] >= 0
        assert 0.5 <= row["power_factor"] <= 1.0
        assert row["voltage_v"] > 180


def test_bootstrap_makes_dashboard_numbers_non_zero(seeded_home):
    """The seeded demo home must have consumption 'today' after bootstrapping."""
    home = seeded_home["home_id"]
    bootstrap.ensure_demo_ready(home)
    rows = [dict(r) for r in store.fetch_appliance_readings(
        home, since=energy.window_since(24))]
    assert rows, "last 24 h must contain readings"
    assert energy.hourly_consumption(rows), "hourly series must not be empty"
    summary = __import__("capstone_api").energy_summary(home)
    assert summary["today_kwh"] > 0
    assert summary["today_cost"] > 0


def test_grid_current_state_refreshes_when_stale():
    """A stored grid condition older than the window is replaced, not reused."""
    old_ts = (datetime.now() - timedelta(days=3)).strftime(grid.TS_FORMAT)
    grid.persist_grid_state({
        "timestamp": old_ts, "demand_level": "CRITICAL", "grid_load": 99.0,
        "electricity_price": 12.0, "carbon_intensity": 640.0,
        "status": "stale",
    })
    state = grid.current_state()
    assert state["timestamp"] != old_ts
    assert state["status"] != "stale"
    # A forced level is still honoured (used by the demo "peak grid" step).
    forced = grid.current_state(force_level="HIGH_DEMAND")
    assert forced["demand_level"] == "HIGH_DEMAND"


def test_grid_history_does_not_duplicate():
    """Rebuilding the grid history window is idempotent."""
    grid.simulate_history(7)
    first = len(store.fetch_grid_conditions(10_000))
    grid.simulate_history(7)
    second = len(store.fetch_grid_conditions(10_000))
    assert second == first


def test_bootstrap_reports_schema_not_ready_gracefully():
    """No crash if the schema has not been created yet (defensive path)."""
    report = bootstrap.ensure_demo_ready("HOME-NOPE", refresh_ai=False)
    assert report["action"] in ("seeded", "fresh", "skipped")
