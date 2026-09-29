# Database Schema

Engine: **SQLite** (`backend/energy.db`) via a thin Firestore-style data
layer (`backend/store.py`). The schema mirrors the capstone's Firestore
collection design, so swapping in Firebase later means replacing `store.py`
only — call sites stay unchanged.

Two schema groups coexist:

1. **Legacy stabiliser tables** (`database.py`): `readings`,
   `stabilizer_readings` — whole-home grid data feeding `/api/current` etc.
2. **Capstone collections** (`store.py`): everything below.

## homes
| Field | Type | Notes |
|---|---|---|
| home_id | TEXT PK | e.g. `HOME-001` |
| owner_id | TEXT | demo owner uid |
| location | TEXT | e.g. Chennai, IN |
| electricity_provider | TEXT | e.g. TANGEDCO |
| tariff_per_kwh | REAL | fallback tariff (₹/kWh) |
| monthly_budget | REAL | budget for alerting |

## appliances
`appliance_id` (PK, e.g. `ac`), `home_id`, `name`, `category`,
`rated_power_w` (REAL), `status` (on/off/auto), `created_at`.
Nine demo appliances are seeded: AC, Refrigerator, TV, Washing Machine,
Water Heater, Lights, Computer, Microwave, Fan.

## appliance_readings  (smart-meter ingestion)
| Field | Type | Notes |
|---|---|---|
| reading_id | TEXT PK | unique per reading |
| home_id | TEXT | indexed |
| appliance_id | TEXT | indexed |
| timestamp | TEXT | `YYYY-MM-DDTHH:MM:SS`, indexed |
| voltage_v | REAL | ~230 V |
| current_a | REAL | derived: I = P / (V·PF) |
| power_w | REAL | measured active power |
| energy_kwh | REAL | P (kW) × interval hours |
| power_factor | REAL | 0.5–1.0 |
| frequency_hz | REAL | ~50 Hz |
| is_anomaly | INT | preprocessing outlier flag |

## daily_energy  (aggregates)
`home_id + date` (unique): `total_kwh`, `estimated_cost` (kWh × tariff),
`peak_kwh`, `peak_hour` — recomputed by `demo.recompute_daily` after every
simulation run.

## forecasts
One row per training run: `home_id`, `generated_at`, `horizon_hours`
(1/24/168), `model` ("gradient_boosting"), `mae`, `rmse`, `r2`,
`confidence` (0–1), `payload` (JSON points).

## anomalies
`home_id`, `appliance_id`, `timestamp`, `actual_usage` (kW),
`expected_usage` (kW), `anomaly_score` (0–1), `severity`
(LOW/MEDIUM/HIGH/CRITICAL), `method` (isolation_forest/zscore),
`description` (data-derived explanation), `resolved` (0/1).

## recommendations
`home_id`, `title`, `description`, `category`, `estimated_saving_kwh`,
`estimated_saving_money`, `priority`, `appliance_id`, `recommended_time`,
`created_at`. Regenerated (delete + insert) on each run.

## grid_conditions
`timestamp`, `demand_level` (LOW_DEMAND/NORMAL/HIGH_DEMAND/CRITICAL),
`grid_load` (%), `electricity_price` (₹/kWh), `carbon_intensity`
(gCO₂/kWh), `status` — hourly history from the grid simulator.

## alerts
`home_id` (nullable = global), `severity`, `title`, `message`, `source`
(anomaly / simulation / forecast), `created_at`, `read` (0/1).

## users
`uid` (PK), `name`, `email` (unique), `role` (`user`/`admin`),
`home_id`, `created_at` — demo user `demo@smarthome.local` seeded.
