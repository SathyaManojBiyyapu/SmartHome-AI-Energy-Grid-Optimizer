# AI / ML Methodology

The AI engine lives in `backend/` as three clearly separated modules. Every
number shown in the UI comes from these models or from reproducible
physics calculations — nothing is hardcoded.

## 1. Energy Forecasting — `forecast_ai.py`

**Model:** Gradient Boosting Regressor (`sklearn.ensemble`, 200 estimators,
depth 3, learning rate 0.05) on engineered calendar/lag features.

**Features (per hourly aggregate):**

| Feature | Meaning |
|---|---|
| `hour` | hour of day 0–23 (captures the daily cycle) |
| `dow` | day of week 0–6 (weekday vs weekend behaviour) |
| `lag_24h` | consumption exactly 24 h earlier |
| `lag_168h` | consumption exactly 1 week earlier |
| `roll_24h_mean` | rolling 24 h average (recent trend) |
| `roll_7d_mean` | rolling 7-day average (weekly baseline) |

**Training / evaluation protocol:** the data is split **chronologically** —
the first 80 % of hours train the model, the last 20 % form an untouched
hold-out set. Metrics are computed on the hold-out, never on training data:

* **MAE** — mean absolute error (kWh per hour)
* **RMSE** — root mean squared error (punishes large misses)
* **R²** — variance explained on the hold-out
* **confidence** — heuristic derived from hold-out R², discounted for
  longer horizons (1 h > 24 h > 7 d)

**Forecast generation:** the model predicts recursively — each predicted
hour becomes the `lag_24h` input for the next step — for horizons of 1, 24
or 168 hours. Each run is persisted in the `forecasts` collection together
with its metrics so the dashboard can display *Actual vs Predicted* and the
AI Insights page can show model performance.

**Why not ARIMA?** Gradient boosting handles the multi-seasonal, appliance-
driven profile better with the small (30-day) demo dataset and trains in
under two seconds, keeping the demo interactive.

## 2. Anomaly Detection — `anomaly.py`

Two complementary detectors trained per appliance on the last 30 days of
cleaned readings (minimum 40 training points):

1. **Isolation Forest** (`sklearn.ensemble`, 60 trees, contamination 0.03)
   over the feature vector `[hour, day-of-week, power_w]`. It learns each
   appliance's normal operating envelope and flags readings that are easy
   to "isolate" — e.g. an AC drawing 4.5 kW at 19:00 when it normally draws
   ~2 kW.
2. **Z-score** — per hour-of-day bucket, a reading is flagged when its
   power exceeds the appliance's historical mean for that hour by more
   than 2.5 standard deviations. This acts as an interpretable secondary
   check.

**Fusion & severity:** the Isolation Forest score is normalised to 0–1 and
floored by the relative deviation from the hour-of-day expected value
(+100 % over expected ≈ 0.4, +200 % ≈ 0.8). The fused score plus the
deviation percentage classify into:

| Severity | Rule |
|---|---|
| CRITICAL | score ≥ 0.9 or deviation ≥ 150 % |
| HIGH | score ≥ 0.75 or deviation ≥ 90 % |
| MEDIUM | score ≥ 0.6 or deviation ≥ 45 % |
| LOW | everything above the 20 % reporting threshold |

**Explainability:** every anomaly stores a data-derived explanation such as
> "AC consumption is approximately 115 % above its normal historical
> pattern for the 19:00 time period."

computed from `actual`, `expected` and the hour bucket — never template text.

## 3. Peak Demand & Contribution — `energy.py`

Pure aggregation over hourly kWh buckets: the **peak hour** is the hour
with the highest total household energy, reported with peak / average /
minimum load and a 24-hour profile. Each appliance's **contribution** to
the peak hour is its share of that hour's kWh (e.g. AC 52 %, Water Heater
20 %, Lights 8 %…).

## 4. Optimisation & Recommendations — `capstone_api.generate_recommendations`

Rule-based engine grounded in measured data and live grid prices:

1. **Top-consumer analysis** — identifies the appliance with the largest
   7-day share and quantifies a 10 % reduction opportunity in kWh and ₹.
2. **Peak-window detection** — flags evening peaks (17:00–23:00) with
   measured peak vs average kWh.
3. **Flexible-load shifting** — computes flexible-appliance kWh
   (washing machine, water heater, dryer, EV) consumed inside the
   18:00–22:00 peak window and prices the shift at HIGH_DEMAND vs
   LOW_DEMAND tariffs. Shifting saves **cost, not energy**, so
   `estimated_saving_kwh` stays 0 — the claim matches the physics.
4. **Anomaly follow-up** — surfaces the latest unresolved anomaly and
   prices the excess energy.
5. **Forecast comparison** — compares tomorrow's predicted consumption
   with the 7-day average.

Priorities (high/medium) are assigned from share, deviation and forecast
spread, and every recommendation is persisted to Firestore-style
`recommendations` collection for the dashboard.
