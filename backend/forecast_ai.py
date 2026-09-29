"""AI module 1: energy consumption forecasting (Gradient Boosting).

Trains a scikit-learn GradientBoostingRegressor on the hourly energy series
aggregated from per-appliance smart-meter readings.

Features (all derived from the data, no hardcoded values):
  hour, sin(hour), cos(hour), day-of-week, is_weekend,
  lag-1  (previous hour kWh),
  lag-24 (same hour, previous day kWh),
  rolling mean of the last 24 hours.

The chronological hold-out (last 20%) provides honest performance metrics:
MAE, RMSE and R^2, which are stored with every forecast run and displayed on
the AI Insights page. Multi-step forecasts use recursive prediction with lag
updates. Every forecast also carries a plain-language explanation of the
drivers the model found (feature importances + detected peak hours).
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

import energy
import store

TS = energy.TS_FORMAT
MODEL_NAME = "gradient_boosting_v1"
MIN_TRAIN_POINTS = 96  # ~4 days of hourly data


def build_hourly_series(rows: list[dict]) -> list[dict]:
    """Home-level hourly kWh series from per-appliance readings."""
    hourly = energy.hourly_consumption(rows)
    return [
        {"ts": energy.parse_ts(h["timestamp"]), "kwh": h["kwh"]}
        for h in hourly if energy.parse_ts(h["timestamp"]) is not None
    ]


def _feature_row(hour: float, dow: int, lag1: float, lag24: float,
                 roll24: float) -> list[float]:
    return [
        hour,
        math.sin(hour / 24.0 * 2.0 * math.pi),
        math.cos(hour / 24.0 * 2.0 * math.pi),
        float(dow),
        1.0 if dow >= 5 else 0.0,
        lag1,
        lag24,
        roll24,
    ]


FEATURE_NAMES = [
    "hour", "hour_sin", "hour_cos", "day_of_week", "is_weekend",
    "lag_1h_kwh", "lag_24h_kwh", "rolling_24h_mean",
]


def _dataset(series: list[dict]) -> tuple[np.ndarray, np.ndarray, list[int]]:
    """Build the supervised dataset. Returns X, y and the series index of
    each sample. Indices < 24 are skipped (they lack a full 24h lookback)."""
    X: list[list[float]] = []
    y: list[float] = []
    idx: list[int] = []
    values = [s["kwh"] for s in series]
    for i in range(24, len(series)):
        ts = series[i]["ts"]
        hour = ts.hour + ts.minute / 60.0
        lag1 = values[i - 1]
        lag24 = values[i - 24]
        roll24 = float(np.mean(values[i - 24:i]))
        X.append(_feature_row(hour, ts.weekday(), lag1, lag24, roll24))
        y.append(values[i])
        idx.append(i)
    return np.asarray(X, dtype=float), np.asarray(y, dtype=float), idx


def _predict_features(hour: float, dow: int, lag1: float, lag24: float,
                      roll24: float, model) -> float:
    row = np.asarray([_feature_row(hour, dow, lag1, lag24, roll24)], dtype=float)
    return max(0.0, float(model.predict(row)[0]))


def _explanation(model, series: list[dict], horizon: int) -> dict:
    """Data-derived explainability for the forecast (shown on the AI page)."""
    importances = model.feature_importances_
    ranked = sorted(zip(FEATURE_NAMES, importances), key=lambda kv: -kv[1])
    top = [
        {"feature": name, "importance": round(float(imp), 3)}
        for name, imp in ranked[:4]
    ]
    peak_hours: dict[int, float] = {}
    for s in series:
        peak_hours[s["ts"].hour] = peak_hours.get(s["ts"].hour, 0.0) + s["kwh"]
    n_days = max(1.0, len(series) / 24.0)
    hourly_avg = {h: v / n_days for h, v in peak_hours.items()}
    best = max(hourly_avg, key=lambda h: hourly_avg[h])
    return {
        "model": MODEL_NAME,
        "top_features": top,
        "avg_hourly_kwh": round(float(np.mean([s["kwh"] for s in series])), 3),
        "busiest_hour": best,
        "busiest_hour_avg_kwh": round(hourly_avg[best], 3),
        "horizon_hours": horizon,
        "n_training_points": len(series),
        "summary": (
            f"The gradient-boosting model was trained on {len(series)} hourly "
            f"points. The strongest drivers are "
            f"{top[0]['feature'].replace('_', ' ')} and "
            f"{top[1]['feature'].replace('_', ' ')}: consumption peaks around "
            f"{best:02d}:00 with an average of {hourly_avg[best]:.2f} kWh/h."
        ),
    }

ALLOWED_HORIZONS = (1, 24, 168)


def run_forecast(home_id: str, horizon_hours: int = 24) -> dict:
    """Train, backtest and forecast, then persist the result."""
    if horizon_hours not in ALLOWED_HORIZONS:
        raise ValueError(
            f"horizon_hours must be one of {ALLOWED_HORIZONS}"
        )
    since = energy.window_days(30)
    rows = [dict(r) for r in store.fetch_appliance_readings(home_id, since=since)]
    series = build_hourly_series(rows)
    if len(series) < MIN_TRAIN_POINTS:
        return {
            "home_id": home_id,
            "ok": False,
            "error": (
                f"Not enough history to train the model: {len(series)} hourly "
                f"points available, {MIN_TRAIN_POINTS} needed. Generate demo "
                f"data first."
            ),
        }

    X, y, idx = _dataset(series)
    split = max(1, int(0.8 * len(X)))  # chronological hold-out
    X_train, y_train = X[:split], y[:split]
    X_test, y_test = X[split:], y[split:]

    model = GradientBoostingRegressor(
        n_estimators=200, learning_rate=0.05, max_depth=3,
        subsample=0.9, random_state=42,
    )
    model.fit(X_train, y_train)

    metrics: dict[str, float | None] = {"mae": None, "rmse": None, "r2": None}
    backtest: list[dict] = []
    if len(X_test) >= 3:
        y_pred = np.maximum(0.0, model.predict(X_test))
        metrics["mae"] = round(float(mean_absolute_error(y_test, y_pred)), 4)
        metrics["rmse"] = round(
            float(math.sqrt(mean_squared_error(y_test, y_pred))), 4
        )
        metrics["r2"] = round(float(r2_score(y_test, y_pred)), 4)
        backtest = [
            {
                "timestamp": series[i]["ts"].strftime(TS),
                "actual_kwh": round(float(a), 4),
                "predicted_kwh": round(float(p), 4),
            }
            for i, a, p in zip(idx[split:], y_test, y_pred)
        ]

    # --- recursive multi-step forecast from the last known point ---
    history = [s["kwh"] for s in series]
    start = series[-1]["ts"]
    points: list[dict] = []
    for step in range(1, horizon_hours + 1):
        ts = start + timedelta(hours=step)
        pred = _predict_features(
            ts.hour, ts.weekday(), history[-1], history[-24],
            float(np.mean(history[-24:])), model,
        )
        history.append(pred)
        points.append({
            "timestamp": ts.strftime(TS),
            "predicted_kwh": round(pred, 4),
        })

    confidence = _confidence(metrics, horizon_hours)
    explanation = _explanation(model, series, horizon_hours)
    payload = json.dumps({
        "points": points,
        "backtest": backtest[-72:],  # last 72 points for the chart
        "metrics": metrics,
        "explanation": explanation,
    })

    generated_at = datetime.now().strftime(TS)
    store.save_forecast(
        home_id, generated_at, horizon_hours, MODEL_NAME,
        metrics["mae"], metrics["rmse"], metrics["r2"], payload, confidence,
    )
    return {
        "home_id": home_id,
        "ok": True,
        "generated_at": generated_at,
        "horizon_hours": horizon_hours,
        "model": MODEL_NAME,
        "metrics": metrics,
        "confidence": confidence,
        "points": points,
        "backtest": backtest[-72:],
        "explanation": explanation,
    }


def _confidence(metrics: dict, horizon: int) -> float:
    """Confidence heuristic from hold-out R^2 and the forecast horizon."""
    r2 = metrics.get("r2")
    base = 0.5 if r2 is None else min(0.95, max(0.35, 0.5 + 0.45 * r2))
    if horizon > 24:
        base -= 0.05
    if horizon > 48:
        base -= 0.05
    return round(max(0.3, base), 3)


def latest_or_run(home_id: str, horizon_hours: int = 24) -> dict:
    """Return the newest stored forecast for the horizon, or run a new one."""
    if horizon_hours not in ALLOWED_HORIZONS:
        raise ValueError(f"horizon_hours must be one of {ALLOWED_HORIZONS}")
    row = store.fetch_latest_forecast(home_id, horizon_hours)
    if row is not None:
        payload = json.loads(row["payload"])
        return {
            "home_id": home_id,
            "ok": True,
            "generated_at": row["generated_at"],
            "horizon_hours": row["horizon_hours"],
            "model": row["model"],
            "metrics": {"mae": row["mae"], "rmse": row["rmse"], "r2": row["r2"]},
            "confidence": row["confidence"],
            "points": payload["points"],
            "backtest": payload.get("backtest", []),
            "explanation": payload.get("explanation", {}),
            "cached": True,
        }
    return run_forecast(home_id, horizon_hours)

