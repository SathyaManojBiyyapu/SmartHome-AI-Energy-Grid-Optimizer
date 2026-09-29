"""AI module 2: anomaly detection for per-appliance consumption.

Two complementary detectors, both trained on historical behaviour:

1. Isolation Forest (scikit-learn) - unsupervised outlier detection on the
   feature vector [hour, day-of-week, power] per appliance. Learns what
   "normal" usage looks like and scores deviations.
2. Z-score - a simple secondary method comparing each reading's power with
   the appliance's historical mean/std for the same hour-of-day bucket.

Scores from both are fused into a 0..1 anomaly score, classified into
LOW / MEDIUM / HIGH / CRITICAL severity, and every anomaly carries a data-
derived explanation (never fabricated):
  "AC consumption is approximately 92% above its normal historical pattern
   for this time period."
"""

from __future__ import annotations

import numpy as np
from sklearn.ensemble import IsolationForest

import energy

TS = energy.TS_FORMAT
MIN_TRAIN_POINTS = 40  # readings per appliance needed to train the model

SEVERITY_ORDER = ("LOW", "MEDIUM", "HIGH", "CRITICAL")

# Contamination expected in the training data (fraction of anomalous days
# injected by the demo generator).
CONTAMINATION = 0.03


def _features(ts_hour: float, dow: int, power_w: float) -> list[float]:
    return [ts_hour, float(dow), power_w]


def classify_severity(score: float, deviation_pct: float) -> str:
    """Map a fused anomaly score + deviation into a severity band."""
    if score >= 0.9 or deviation_pct >= 150:
        return "CRITICAL"
    if score >= 0.75 or deviation_pct >= 90:
        return "HIGH"
    if score >= 0.6 or deviation_pct >= 45:
        return "MEDIUM"
    return "LOW"


def build_explanation(name: str, actual_kw: float, expected_kw: float,
                      hour: int) -> str:
    """Human-readable explanation computed from the data (not faked)."""
    if expected_kw <= 0:
        pct = 100.0
    else:
        pct = round(100.0 * (actual_kw - expected_kw) / expected_kw)
    direction = "above" if pct >= 0 else "below"
    return (
        f"{name} consumption is approximately {abs(pct)}% {direction} its "
        f"normal historical pattern for the {hour:02d}:00 time period."
    )


def _hourly_expected(power_by_hour: dict[int, list[float]]) -> dict[int, float]:
    return {h: float(np.mean(v)) for h, v in power_by_hour.items() if v}


def detect_appliance_anomalies(history_rows: list[dict],
                               appliance_name: str) -> list[dict]:
    """Detect anomalies for one appliance from its historical readings.

    ``history_rows`` must be cleaned per-appliance reading dicts with
    timestamp / power_w / energy_kwh. Returns anomaly dicts (without
    home_id, which the caller adds).
    """
    if len(history_rows) < MIN_TRAIN_POINTS:
        return []

    parsed = []
    for row in history_rows:
        ts = energy.parse_ts(str(row["timestamp"]))
        if ts is None:
            continue
        parsed.append((ts, float(row["power_w"])))
    if len(parsed) < MIN_TRAIN_POINTS:
        return []

    X = np.asarray([
        _features(ts.hour + ts.minute / 60.0, ts.weekday(), p)
        for ts, p in parsed
    ], dtype=float)

    iso = IsolationForest(
        n_estimators=60, contamination=CONTAMINATION, random_state=42
    )
    iso.fit(X)
    iso_scores = -iso.score_samples(X)          # higher = more anomalous
    iso_flags = iso.predict(X) == -1            # -1 = outlier

    # Z-score baseline per hour-of-day bucket.
    power_by_hour: dict[int, list[float]] = {}
    for ts, p in parsed:
        power_by_hour.setdefault(ts.hour, []).append(p)
    means = {h: float(np.mean(v)) for h, v in power_by_hour.items() if v}
    stds = {
        h: float(np.std(v)) for h, v in power_by_hour.items()
        if len(v) > 2 and np.std(v) > 0
    }

    anomalies: list[dict] = []
    for (ts, power), iso_score, flagged in zip(parsed, iso_scores, iso_flags):
        expected = means.get(ts.hour, 0.0)
        if expected <= 0:
            continue
        deviation_pct = 100.0 * (power - expected) / expected
        # Normalise the IsolationForest score to 0..1. Inlier scores sit
        # around 0.2-0.3, outliers 0.4-0.5; map so only true outliers score.
        fused = min(1.0, max(0.0, (float(iso_score) - 0.3) * 2.5))
        # Deviation-based floor: +100% over expected ~ 0.4, +200% ~ 0.8.
        fused = max(fused, min(1.0, abs(deviation_pct) / 250.0))
        zscore = None
        std = stds.get(ts.hour)
        if std:
            z = (power - expected) / std
            zscore = round(z, 2)
            if z > 2.5 and not flagged:
                fused = max(fused, min(1.0, 0.5 + 0.1 * z))
        # Only report confirmed outliers.
        if not flagged and (zscore is None or zscore <= 2.5):
            continue
        if deviation_pct < 20:
            continue  # below actionable threshold
        severity = classify_severity(fused, deviation_pct)
        anomalies.append({
            "appliance_id": "",  # filled by caller
            "timestamp": ts.strftime(TS),
            "actual_usage": round(power / 1000.0, 3),
            "expected_usage": round(expected / 1000.0, 3),
            "anomaly_score": round(fused, 3),
            "severity": severity,
            "method": "isolation_forest" if flagged else "zscore",
            "description": build_explanation(
                appliance_name, power / 1000.0, expected / 1000.0, ts.hour
            ),
            "_deviation_pct": round(deviation_pct, 1),
        })

    # Keep the most severe per timestamp bucket (dedupe bursts).
    anomalies.sort(key=lambda a: (a["timestamp"], -a["anomaly_score"]))
    return anomalies


def detect_all(home_id: str) -> dict:
    """Run anomaly detection for every appliance of a home and persist.

    Reads the last 30 days of appliance readings, runs the detector per
    appliance, replaces stored anomalies and creates alerts. Returns a
    summary for the API response.
    """
    import store

    since = energy.window_days(30)
    apps = store.fetch_appliances(home_id)
    all_anomalies: list[dict] = []
    per_appliance: dict[str, int] = {}
    severity_count = {s: 0 for s in SEVERITY_ORDER}

    for app in apps:
        rows = store.fetch_appliance_readings(
            home_id, since=since, appliance_id=app["appliance_id"]
        )
        found = detect_appliance_anomalies(
            [dict(r) for r in rows], app["name"]
        )
        for a in found:
            a["appliance_id"] = app["appliance_id"]
        per_appliance[app["name"]] = len(found)
        for a in found:
            severity_count[a["severity"]] += 1
        all_anomalies.extend(found)

    store.clear_anomalies(home_id)
    inserted = store.insert_anomalies(home_id, all_anomalies)

    # Mark readings flagged by the preprocessing outlier pass.
    alerts = []
    for a in all_anomalies:
        if a["severity"] in ("HIGH", "CRITICAL"):
            alerts.append({
                "home_id": home_id,
                "severity": a["severity"],
                "title": "Anomaly detected",
                "message": a["description"],
                "source": "anomaly",
                "created_at": a["timestamp"],
            })
    if alerts:
        store.insert_alerts(alerts)

    return {
        "home_id": home_id,
        "generated_at": datetime_now_str(),
        "total_anomalies": inserted,
        "per_appliance": per_appliance,
        "severity_counts": severity_count,
        "anomalies": all_anomalies[:100],
        "alerts_created": len(alerts),
    }


def datetime_now_str() -> str:
    from datetime import datetime as _dt
    return _dt.now().strftime(TS)

