"""Tests for anomaly detection, forecasting and recommendations.

Uses a synthetic 10-day appliance history so the tests stay fast but still
exercise the real IsolationForest/z-score pipeline end to end.
"""

import math
from datetime import datetime, timedelta

import energy
import anomaly as anomaly_mod


def _synthetic_history(days=10, base_w=1500, evening_w=2000, spike=None):
    """Hourly readings: appliance 'off' overnight, base day load, evening ramp."""
    rows = []
    start = datetime(2026, 9, 1)
    for d in range(days):
        for h in range(24):
            ts = start + timedelta(days=d, hours=h)
            if 18 <= h < 23:
                power = evening_w
            elif 6 <= h < 18:
                power = base_w
            else:
                power = 50.0
            if spike and (d, h) == spike:
                power = 4500.0  # injected abnormal reading
            rows.append({
                "timestamp": ts.strftime(energy.TS_FORMAT),
                "power_w": power,
                "energy_kwh": power / 1000.0,
                "appliance_id": "ac",
            })
    return rows


def test_anomaly_detects_injected_spike():
    rows = _synthetic_history(days=10, spike=(5, 19))
    found = anomaly_mod.detect_appliance_anomalies(rows, "AC")
    assert found, "injected 4.5 kW evening spike must be detected"
    spike_hits = [
        a for a in found
        if a["timestamp"] == "2026-09-06T19:00:00"
    ]
    assert spike_hits, f"spike hour missing from {[(a['timestamp']) for a in found]}"
    hit = spike_hits[0]
    assert hit["actual_usage"] > 4.0
    assert hit["expected_usage"] < 2.5
    assert hit["severity"] in ("HIGH", "CRITICAL")
    assert "AC" in hit["description"]
    assert "above" in hit["description"]


def test_anomaly_low_false_positives_on_clean_data():
    rows = _synthetic_history(days=10)
    found = anomaly_mod.detect_appliance_anomalies(rows, "AC")
    # Perfectly regular data should produce at most a couple of flags.
    assert len(found) <= 3


def test_anomaly_severity_ordering():
    assert anomaly_mod.classify_severity(0.95, 200) == "CRITICAL"
    assert anomaly_mod.classify_severity(0.8, 100) == "HIGH"
    assert anomaly_mod.classify_severity(0.65, 50) == "MEDIUM"
    assert anomaly_mod.classify_severity(0.3, 10) == "LOW"


def test_anomaly_explanation_percent_is_computed():
    explanation = anomaly_mod.build_explanation("AC", 4.5, 2.0, 19)
    assert "125%" in explanation  # (4.5-2.0)/2.0 = 125%
    assert "19:00" in explanation


def test_anomaly_needs_training_data():
    found = anomaly_mod.detect_appliance_anomalies(
        _synthetic_history(days=1), "AC")
    assert found == []  # below MIN_TRAIN_POINTS


# ---------------------------------------------------------------------------
# Forecasting
# ---------------------------------------------------------------------------
def test_forecast_runs_and_scores(seeded_home):
    import forecast_ai
    fc = forecast_ai.run_forecast(seeded_home["home_id"], 24)
    assert len(fc["points"]) == 24
    assert fc["model"]
    m = fc["metrics"]
    assert m["mae"] is not None and m["rmse"] is not None
    assert m["r2"] is not None
    assert 0.0 <= fc["confidence"] <= 1.0
    # Predictions must be positive, finite and plausible for a household.
    for p in fc["points"]:
        assert 0.0 < p["predicted_kwh"] < 10.0
        assert math.isfinite(p["predicted_kwh"])


def test_forecast_horizons(seeded_home):
    import forecast_ai
    for h in (1, 24, 168):
        fc = forecast_ai.run_forecast(seeded_home["home_id"], h)
        assert len(fc["points"]) == h


def test_forecast_rejects_bad_horizon(seeded_home):
    import forecast_ai
    try:
        forecast_ai.run_forecast(seeded_home["home_id"], 7)
        assert False, "should raise"
    except ValueError:
        pass


# ---------------------------------------------------------------------------
# Recommendations
# ---------------------------------------------------------------------------
def test_recommendations_generated_from_data(seeded_home):
    import capstone_api as cap
    result = cap.generate_recommendations(seeded_home["home_id"])
    recs = result["recommendations"]
    assert result["count"] >= 3
    titles = {r["title"] for r in recs}
    # Data-driven rules that must fire for the seeded demo home.
    assert any("dominates" in t for t in titles)
    assert any("peak" in t.lower() for t in titles)
    assert any("Shift flexible loads" in t for t in titles)
    for r in recs:
        assert r["priority"] in ("low", "medium", "high")
        assert r["estimated_saving_money"] >= 0.0
        assert r["description"]
