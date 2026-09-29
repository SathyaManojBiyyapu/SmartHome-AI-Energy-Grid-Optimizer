"""AI forecast for home energy consumption using scikit-learn.

Uses a RandomForestRegressor trained on the 15-minute history stored in
SQLite. Features are time-of-day signals (hour, sin/cos, weekday), a synthetic
temperature curve and the most recent consumption value. The model predicts
the next ``hours`` on a 15-minute grid, which is aggregated to hourly points
for the API.
"""

import math
from datetime import datetime, timedelta

import numpy as np
from sklearn.ensemble import RandomForestRegressor

from database import fetch_all

_cached_signature: int | None = None
_model: RandomForestRegressor | None = None

MIN_TRAIN_POINTS = 48
PEAK_THRESHOLD_KW = 5.0


def _temp_kw(hour: float) -> float:
    """Synthetic daily temperature curve (seasonal air-conditioning signal)."""
    return 20.0 + 5.0 * math.sin((hour - 9.0) / 24.0 * 2.0 * math.pi)


def _features(hour: float, dow: int, daily_mean: float, lag: float) -> list[float]:
    return [
        hour,
        math.sin(hour / 24.0 * 2.0 * math.pi),
        math.cos(hour / 24.0 * 2.0 * math.pi),
        float(dow),
        _temp_kw(hour),
        daily_mean,
        lag,
    ]


def _resample_15min(rows) -> list[dict]:
    """Keep the latest power value per 15-minute bucket, ascending by time."""
    buckets: dict[datetime, float] = {}
    for r in rows:
        ts = datetime.strptime(r["timestamp"], "%Y-%m-%dT%H:%M:%S")
        key = ts.replace(
            minute=(ts.minute // 15) * 15, second=0, microsecond=0
        )
        buckets[key] = float(r["power_kw"])
    return [{"ts": key, "power_kw": buckets[key]} for key in sorted(buckets)]


def _train(series: list[dict]) -> RandomForestRegressor:
    daily_mean = float(np.mean([s["power_kw"] for s in series]))
    X: list[list[float]] = []
    y: list[float] = []
    for i, sample in enumerate(series):
        ts = sample["ts"]
        hour = ts.hour + ts.minute / 60.0
        lag = series[i - 1]["power_kw"] if i > 0 else sample["power_kw"]
        X.append(_features(hour, ts.weekday(), daily_mean, lag))
        y.append(sample["power_kw"])
    model = RandomForestRegressor(
        n_estimators=120, max_depth=8, min_samples_leaf=2, random_state=42
    )
    model.fit(np.asarray(X, dtype=float), np.asarray(y, dtype=float))
    return model


def _get_model(rows, series: list[dict]) -> RandomForestRegressor | None:
    global _cached_signature, _model
    if len(series) < MIN_TRAIN_POINTS:
        return None
    signature = len(rows)
    if _cached_signature != signature or _model is None:
        _model = _train(series)
        _cached_signature = signature
    return _model


def _seasonal_fallback(hour: float, series: list[dict]) -> float:
    """Naive baseline when there is not enough data to train sklearn."""
    if not series:
        return 1.5
    h0 = int(hour) % 24
    h1 = (h0 + 1) % 24
    pool0 = [s["power_kw"] for s in series if s["ts"].hour == h0]
    pool1 = [s["power_kw"] for s in series if s["ts"].hour == h1]
    v0 = float(np.mean(pool0)) if pool0 else 1.5
    v1 = float(np.mean(pool1)) if pool1 else 1.5
    return v0 + (v1 - v0) * (hour - int(hour))


def forecast_hours(hours: int = 24) -> list[dict]:
    """Return hourly forecast points for the next `hours` hours."""
    rows = fetch_all()
    series = _resample_15min(rows)
    model = _get_model(rows, series)

    daily_mean = (
        float(np.mean([s["power_kw"] for s in series])) if series else 2.0
    )
    lag = series[-1]["power_kw"] if series else 1.5
    start_ts = series[-1]["ts"] if series else datetime.now()

    hourly: dict[datetime, float] = {}
    cur = start_ts
    for _ in range(hours * 4):
        cur += timedelta(minutes=15)
        hour = cur.hour + cur.minute / 60.0
        if model is not None:
            feats = np.asarray(
                [_features(hour, cur.weekday(), daily_mean, lag)], dtype=float
            )
            pred = max(0.0, float(model.predict(feats)[0]))
        else:
            pred = max(0.0, _seasonal_fallback(hour, series))
        hour_bucket = cur.replace(minute=0, second=0, microsecond=0)
        # Average any sub-hour predictions into one hourly point.
        hourly[hour_bucket] = pred
        lag = pred

    return [
        {
            "timestamp": bucket.strftime("%Y-%m-%dT%H:%M:%S"),
            "power_kw": round(hourly[bucket], 2),
        }
        for bucket in sorted(hourly)
    ]


def next_peak(points: list[dict]) -> dict | None:
    """Return the strongest forecast point that exceeds the peak threshold."""
    if not points:
        return None
    candidate = max(points, key=lambda p: p["power_kw"])
    if candidate["power_kw"] < PEAK_THRESHOLD_KW:
        return None
    return candidate