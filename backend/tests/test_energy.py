"""Tests for the electricity maths (P = V*I*PF, kWh, cost) and the
preprocessing pipeline + aggregations."""

import math
from datetime import datetime

import energy


def test_power_from_voltage_current():
    # 230 V * 8.7 A * 1.0 PF ~= 2001 W
    assert energy.power_from_voltage_current(230, 8.7, 1.0) == pytest_approx(2001.0)
    assert energy.power_from_voltage_current(230, 4.35, 0.9) == pytest_approx(900.45)


def test_current_from_power_roundtrip():
    p = energy.current_from_power(2000, 230, 0.95)
    assert math.isclose(p, 2000 / (230 * 0.95), rel_tol=1e-9)
    back = energy.power_from_voltage_current(230, p, 0.95)
    assert math.isclose(back, 2000, rel_tol=1e-9)


def test_energy_kwh():
    # Spec example: 2 kW for 3 hours = 6 kWh.
    assert energy.energy_kwh(2.0, 3.0) == 6.0
    assert energy.energy_kwh(0.5, 0.5) == 0.25


def test_energy_kwh_rejects_negatives():
    try:
        energy.energy_kwh(-1, 2)
        assert False, "should raise"
    except ValueError:
        pass
    try:
        energy.energy_kwh(1, -2)
        assert False, "should raise"
    except ValueError:
        pass


def test_cost():
    # Spec example: 6 kWh at 8/kWh = 48.
    assert energy.cost(6.0, 8.0) == 48.0
    assert energy.bill_estimate([2.0, 3.0, 1.0], 8.0) == 48.0


def test_power_factor_validation():
    try:
        energy.power_from_voltage_current(230, 1, 1.4)
        assert False, "should raise"
    except ValueError:
        pass


def test_meter_reading_consistency():
    row = energy.meter_reading(
        power_kw=2.0, hours=0.5, power_factor=0.95, voltage=230,
        frequency=50, timestamp=datetime(2026, 9, 21, 19, 0, 0),
        home_id="HOME-001", appliance_id="ac",
    )
    assert row["power_w"] == 2000.0
    assert math.isclose(
        row["current_a"], 2000 / (230 * 0.95), rel_tol=1e-3
    )
    assert row["energy_kwh"] == 1.0  # 2 kW * 0.5 h
    assert row["timestamp"] == "2026-09-21T19:00:00"


def pytest_approx(expected):
    import pytest
    return pytest.approx(expected, rel=1e-9)


# ---------------------------------------------------------------------------
# Preprocessing
# ---------------------------------------------------------------------------
def _reading(ts, power, energy=0.1, pf=0.95, app="ac"):
    return {
        "timestamp": ts, "power_w": power, "energy_kwh": energy,
        "power_factor": pf, "appliance_id": app, "reading_id": "x",
    }


def test_preprocess_drops_bad_timestamps():
    rows = [_reading("not-a-date", 100), _reading("2026-09-21T10:00:00", 100)]
    out = energy.preprocess_readings(rows)
    assert out["report"]["dropped_invalid_timestamp"] == 1
    assert len(out["rows"]) == 1


def test_preprocess_removes_duplicates():
    ts = "2026-09-21T10:00:00"
    rows = [_reading(ts, 100), _reading(ts, 200)]
    out = energy.preprocess_readings(rows)
    assert out["report"]["duplicates_removed"] == 1
    assert len(out["rows"]) == 1
    assert out["rows"][0]["power_w"] == 100  # first occurrence wins


def test_preprocess_rejects_negative_power():
    rows = [_reading("2026-09-21T10:00:00", -50)]
    out = energy.preprocess_readings(rows)
    assert out["report"]["invalid_values_fixed"] == 1
    assert out["report"]["kept"] == 0


def test_preprocess_clamps_power_factor():
    rows = [_reading("2026-09-21T10:00:00", 100, pf=1.7)]
    out = energy.preprocess_readings(rows)
    assert out["report"]["pf_clamped"] == 1
    assert out["rows"][0]["power_factor"] == 1.0


def test_preprocess_flags_outliers():
    # 30 normal readings + one huge spike -> z-score far beyond 3.
    rows = [_reading(f"2026-09-01T{h:02d}:00:00", 1000) for h in range(24)]
    rows.append(_reading("2026-09-02T12:00:00", 50000))
    out = energy.preprocess_readings(rows)
    assert out["report"]["outliers_flagged"] == 1
    assert out["rows"][-1]["is_anomaly"] == 1


# ---------------------------------------------------------------------------
# Aggregations
# ---------------------------------------------------------------------------
def test_hourly_daily_aggregation():
    rows = [
        _reading("2026-09-21T10:10:00", 1000, energy=0.5),
        _reading("2026-09-21T10:40:00", 1000, energy=0.5),
        _reading("2026-09-21T11:10:00", 1000, energy=0.2),
        _reading("2026-09-22T10:10:00", 1000, energy=1.0),
    ]
    hourly = energy.hourly_consumption(rows)
    assert {h["timestamp"]: h["kwh"] for h in hourly} == {
        "2026-09-21T10:00:00": 1.0,
        "2026-09-21T11:00:00": 0.2,
        "2026-09-22T10:00:00": 1.0,
    }
    daily = energy.daily_consumption(rows)
    assert {d["date"]: d["kwh"] for d in daily} == {
        "2026-09-21": 1.2, "2026-09-22": 1.0,
    }


def test_appliance_consumption_sorted_desc():
    rows = [
        _reading("2026-09-21T10:00:00", 1000, energy=1.0, app="ac"),
        _reading("2026-09-21T10:00:00", 1000, energy=2.0, app="tv"),
        _reading("2026-09-21T10:00:00", 1000, energy=0.5, app="fan"),
    ]
    breakdown = energy.appliance_consumption(rows)
    assert [b["appliance_id"] for b in breakdown] == ["tv", "ac", "fan"]


def test_peak_hour_analysis_and_contributions():
    rows = [
        _reading("2026-09-21T19:00:00", 1000, energy=2.0, app="ac"),
        _reading("2026-09-21T19:00:00", 1000, energy=0.5, app="tv"),
        _reading("2026-09-21T19:00:00", 1000, energy=0.5, app="lights"),
        _reading("2026-09-21T05:00:00", 1000, energy=0.2, app="fan"),
    ]
    peak = energy.peak_hour_analysis(rows)
    assert peak["peak_hour"] == 19
    assert peak["peak_kwh"] == 3.0
    contrib = energy.appliance_peak_contribution(rows, 19)
    assert contrib[0]["appliance_id"] == "ac"
    assert contrib[0]["share_pct"] == 66.7  # 2/3 of the peak-hour load
