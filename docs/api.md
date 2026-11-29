# API Reference

Base URL: `http://localhost:8000`. All capstone endpoints are prefixed with
`/api/capstone`. Interactive docs: `/docs` (Swagger UI).

## Dashboard & analytics

| Method | Path | Description |
|---|---|---|
| GET | `/api/capstone/energy/summary` | Top-card KPIs: today's kWh + cost, 24 h peak load, predicted tomorrow, forecast confidence, potential savings, month-to-date bill, live grid state. Every value computed from stored readings. |
| GET | `/api/capstone/energy/hourly?hours=48` | Hourly kWh buckets from preprocessed readings. |
| GET | `/api/capstone/energy/daily?days=30` | Daily kWh + estimated cost series (from `daily_energy`). |
| GET | `/api/capstone/energy/appliance?days=7` | Per-appliance kWh breakdown with share %. |
| GET | `/api/capstone/energy/peak?days=7` | Peak hour, peak/avg/min load, 24 h profile, appliance contribution %. |
| GET | `/api/capstone/analytics/summary?days=30` | Analytics bundle: totals, cost, hourly/daily/weekly series, breakdown, peak, grid. |
| GET | `/api/capstone/energy/export?days=30` | CSV export of the daily history (`filename`, `csv`). |
| GET | `/api/capstone/appliances` | Appliance catalogue + today/week/month kWh and today's cost. |

## AI endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/api/capstone/forecast?horizon=24` | Latest stored forecast (1, 24 or 168 h); runs one if none exists. Returns points + MAE / RMSE / R² / confidence + explanation. |
| POST | `/api/capstone/forecast/run?horizon=24` | Force a fresh Gradient-Boosting training run. |
| GET | `/api/capstone/anomalies?limit=50` | Stored anomalies with severity, scores and explanations. |
| POST | `/api/capstone/anomalies/detect` | Re-run Isolation Forest + z-score detection over 30 days. |
| GET | `/api/capstone/recommendations` | Stored recommendations. |
| POST | `/api/capstone/recommendations/generate` | Regenerate recommendations from live data + grid prices. |
| POST | `/api/capstone/assistant` | Conversational energy assistant. Body `{"message": "..."}` → `{intent, reply, cards, suggestions}` — intent-matched Q&A computed live from the readings (usage, cost, appliances, peak, forecast, anomalies, grid) plus safe actions: "run anomaly detection", "run forecast", "generate recommendations". |

## Live control (appliance switches + voltage response)

| Method | Path | Description |
|---|---|---|
| GET | `/api/capstone/control` | Switch states, instant power/current, house voltage, 90-sample history. |
| POST | `/api/capstone/control/toggle` | Body `{"appliance_id": "ac"}` — flip one appliance; house voltage sags as load rises. `404` for unknown ids. |
| POST | `/api/capstone/control/reset` | Restore the boot state (fridge + fan on). |

## Live meter ticker (real-time data)

`live_meter.py` appends one reading per switched-on appliance every 15 s
(`LIVE_METER_TICK_SECONDS`), using the same `P = V·I·PF` physics, and tops up
today's `daily_energy` aggregate in the same pass.

| Method | Path | Description |
|---|---|---|
| GET | `/api/capstone/live` | Ticker status (`running`, ticks, readings written, kWh written, last tick), switch totals and the newest persisted reading. |
| POST | `/api/capstone/live/tick` | Force one sample immediately; returns `readings_written`, `kwh_added`, appliance ids. |
| POST | `/api/capstone/live/start` | Resume the ticker thread. |
| POST | `/api/capstone/live/stop` | Pause the ticker thread. |

The energy summary additionally returns budget fields: `month_kwh`,
`monthly_budget`, `budget_used_pct`, `projected_month_cost`,
`projected_over_budget`, `days_elapsed`, `days_in_month`.

## Grid, alerts & simulation

| Method | Path | Description |
|---|---|---|
| GET | `/api/capstone/grid` | Current grid condition + last 48 hourly states. The current state is re-sampled whenever the stored one is older than 15 minutes. |
| POST | `/api/capstone/grid/simulate` | Body `{"level": "HIGH_DEMAND"}` — pin a demand state. |
| GET | `/api/capstone/alerts?limit=20` | Alert feed (anomaly, peak, simulation events). |
| POST | `/api/capstone/simulation/generate` | Body `{"mode": "meter", "home_id": "HOME-001"}` where mode is `meter`, `hours24`, `days7`, `days30` or `seed`. |
| POST | `/api/capstone/simulation/anomaly?appliance_id=ac` | Inject a live appliance anomaly (demo step 6). |
| POST | `/api/capstone/demo/seed?days=30` | Full reseed: readings + grid history + anomalies + forecast + recommendations. |
| GET | `/api/capstone/health` | Service health, version + collection row counts. |

## Admin

| Method | Path | Description |
|---|---|---|
| GET | `/api/capstone/admin/users` | Demo user table. |
| GET | `/api/capstone/admin/homes` | Homes with appliance/reading counts. |
| GET | `/api/capstone/admin/overview` | Collection stats, forecast runs, anomaly count, latest grid, recent alerts. |

## Startup bootstrap (automatic, no endpoint)

`bootstrap.ensure_demo_ready()` runs inside the FastAPI lifespan. It seeds an
empty home, gap-fills history older than 3 h, and (re)builds the AI layer
whenever the data moved or the result tables are empty — so the analytics
endpoints never return zeros on a fresh checkout. See
[architecture.md](architecture.md#startup-bootstrap).

## Legacy whole-home + stabiliser endpoints (still active)

`GET /`, `POST /api/login`, `GET /api/current`, `GET /api/history`,
`GET /api/forecast`, `GET /api/optimize`, `GET /api/stabilizer`,
`GET /api/stabilizer/history`, `GET /api/appliances`,
`POST /api/appliances/{id}/toggle`, `GET`/`POST` `/api/auto-mode` — see
`main.py`.

## Error handling

* `400` — validation errors (unknown mode, invalid horizon/level, no data yet)
* `401` — invalid login
* `404` — unknown home / appliance / route
* `500` — unexpected failures (FastAPI default handler)
