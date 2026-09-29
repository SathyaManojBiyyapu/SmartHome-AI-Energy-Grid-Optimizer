# System Architecture

```
SMART HOME (simulated IoT devices, 9 appliances)
        │  appliance-level behaviour models (demo.py / simulator.py)
        ▼
SMART METER READINGS  ── P = V·I·PF, energy = kW·h per interval
        ▼
DATA INGESTION  (POST /api/capstone/simulation/generate, meter endpoint)
        ▼
PREPROCESSING PIPELINE (energy.preprocess_readings)
  1. timestamp normalisation      4. power-factor clamp (0.5–1.0)
  2. de-duplication               5. 3σ outlier flagging
  3. negative/invalid rejection   → validation report returned to caller
        ▼
DATABASE (SQLite; schema mirrors the Firestore collections)
  homes · appliances · appliance_readings · daily_energy
  forecasts · anomalies · recommendations · grid_conditions · alerts · users
        ▼
AI ENGINE
  ├── Energy Forecasting   Gradient-Boosting regression, per-hour features
  ├── Anomaly Detection    Isolation Forest + hour-of-day z-score fusion
  ├── Peak Load Analysis   hourly profile, peak hour, appliance shares
  └── Consumption Analysis hourly/daily/weekly/appliance aggregations
        ▼
OPTIMIZATION ENGINE  (flexible-load shifting vs grid price levels)
        ▼
RECOMMENDATION ENGINE (rule-based on real data, quantified savings)
        ▼
DASHBOARD + ALERTS  (React SPA, polling; severity-coloured alert feed)
```

## Modules (backend/)

| Module | Responsibility |
| --- | --- |
| `main.py` | FastAPI app; mounts the legacy MVP routes + `capstone_api.router`; runs the startup bootstrap |
| `capstone_api.py` | All capstone endpoints, energy summary, recommendations |
| `bootstrap.py` | First-run / stale-data bootstrap: seed or gap-fill history, rebuild the AI layer |
| `database.py` | SQLite connection + schema bootstrap |
| `store.py` | Collection helpers (insert/fetch/upsert for every table) |
| `energy.py` | Electricity maths, preprocessing pipeline, aggregations |
| `demo.py` | Appliance catalogue + behavioural smart-meter simulator |
| `forecast_ai.py` | Gradient-Boosting forecaster + hold-out metrics |
| `anomaly.py` | Isolation Forest + z-score anomaly detection |
| `live_control.py` | In-memory appliance switches + voltage-sag physics |
| `live_meter.py` | Background ticker: real readings every 15 s for switched-on appliances |
| `grid.py` | Grid simulation: load curve, demand levels, dynamic pricing |
| `simulator.py`, `forecast.py` | Legacy MVP whole-house simulator/forecaster |

## Startup bootstrap

Every number on the dashboard is derived from stored readings, so an empty or
out-of-date database legitimately produces zeros. `bootstrap.ensure_demo_ready()`
(called from the lifespan, before the live simulator starts) removes that
cold-start problem:

1. **catalogue** — the demo home, its 9 appliances and the demo user are upserted
2. **history reaches now**
   * no history (or fewer hourly points than the model needs) → deterministic
     30-day behavioural seed *including* the controlled anomalies the detector
     is expected to find
   * history older than 3 h → the stale tail is deleted and the missing window
     is regenerated with fresh smart-meter readings (no duplicate rows)
   * history current → nothing is written
3. **AI layer** — grid history (7 days), anomaly detection, a 24 h forecast and
   the optimisation recommendations are rebuilt whenever the data moved or the
   result tables are empty
4. **grid freshness** — `grid.current_state()` re-samples the grid when the
   newest stored condition is more than 15 minutes old, so the KPI card and
   Grid Monitor never show a stale demand level or tariff

The whole pass costs ≈1.2 s for a 30-day seed and is skipped entirely when the
database is already current. It is covered by `tests/test_bootstrap.py`.


## Grid simulation

`grid.py` models a double-peak utility load curve (morning + evening ramp).
Load percentage maps to four demand levels with configurable prices:

| Level | Load | Default price |
| --- | --- | --- |
| LOW_DEMAND | < 35 % | ₹5/kWh |
| NORMAL | < 65 % | ₹7/kWh |
| HIGH_DEMAND | < 85 % | ₹9/kWh |
| CRITICAL | ≥ 85 % | ₹12/kWh |

Carbon intensity (gCO₂/kWh) is attached per level. The optimiser uses the
HIGH−LOW price spread to compute genuine cost savings from shifting flexible
loads (washing machine, water heater) into the 10:00–16:00 low-demand window.

## Frontend

`src/capstone/` is mounted at `/capstone` by `main.tsx`:

- `CapstoneApp.tsx` — top navigation + routes
- `pages/Dashboard.tsx` — KPI cards, hourly/daily/forecast/peak/grid charts,
  anomaly + recommendation feeds (also renders the Analytics route)
- `pages/Appliances.tsx` — per-appliance analytics (today/week/month, cost)
- `pages/Control.tsx` — live ON/OFF switches, house voltage/current response
- `pages/Alerts.tsx` — notification feed with severity filters + anomaly table
- `pages/Insights.tsx` — AI insights (forecast, metrics, anomalies, explanations)
- `pages/History.tsx` — historical series + CSV export
- `pages/GridMonitor.tsx` — grid state, price levels, carbon intensity
- `pages/Simulation.tsx` — Demo Mode: the 7-step evaluation scenario
- `pages/System.tsx` — admin overview, collections, alerts
- `api.ts` — typed API client

The legacy MVP dashboard remains at `/` (single-home simulator demo).
