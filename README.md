# Smart Home AI Energy Grid Analyzer

B.Tech capstone project: an AI-powered platform that monitors, analyses,
predicts and optimises household electricity consumption end-to-end.

**Pipeline:** Smart-meter simulation → ingestion → preprocessing → database →
AI engine (forecasting · anomaly detection · peak analysis) → optimisation →
recommendations → dashboard + alerts.

## Quick start

### One command (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

Creates the venv, installs both dependency sets, starts the backend (waits for
`/api/capstone/health`) and the Vite dev server, then prints the URLs.
`-Check` prints the planned steps without starting anything; `-SkipInstall`
skips provisioning when the venv and `node_modules` already exist.

After the first setup, the shorter command is:

```powershell
npm start
```

Do not use `npm run dev` by itself for normal use: that starts only the
frontend, while the dashboard also requires the FastAPI backend on port 8000.

### Manual (two terminals)

Backend (FastAPI + SQLite + scikit-learn), http://localhost:8000:

```bash
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m uvicorn main:app --reload --port 8000
```

Frontend (React + Vite + TypeScript + Recharts), http://localhost:5173:

```bash
npm install
npm run dev
```

Then open **http://localhost:5173/capstone** — the capstone dashboard. The
demo home `HOME-001` bootstraps itself on backend startup
(`bootstrap.ensure_demo_ready()`, see
[docs/architecture.md](docs/architecture.md#startup-bootstrap)): a fresh
checkout seeds 30 days of readings plus the AI layer automatically, and a
database that has gone stale has its missing window gap-filled, so the
dashboard is never empty. Use **Demo Mode** (top nav) to replay the full
capstone scenario in a few minutes:

1. *Seed 30 days* — realistic historical readings (with controlled anomalies)
2. *Simulate smart meter* — live appliance-level readings
3. *Dashboard* — consumption, cost, peak load, grid state
4. *Simulate peak grid* — grid moves to HIGH_DEMAND / CRITICAL pricing
5. *Inject anomaly* — e.g. AC jumps to ~4.5 kW
6. *Run detection* — Isolation Forest + z-score flag it with an explanation
7. *Run forecast* — 24 h horizon with MAE / RMSE / R²
8. *Generate recommendations* — load-shifting with computed savings

### Run the tests

```bash
cd backend
.venv\Scripts\python -m pytest -q     # 52 tests, isolated temp DB
```

## Technology stack

| Layer | Technology |
| --- | --- |
| Backend | Python, FastAPI, Uvicorn |
| ML | scikit-learn (Gradient Boosting forecasting, Isolation Forest anomalies), NumPy |
| Database | SQLite (collections modelled on the capstone Firestore schema) |
| Frontend | React 19, TypeScript, Vite, React Router, Recharts, lucide-react |
| Tests | pytest (62 tests: physics, preprocessing, AI, API, control, live meter, bootstrap, assistant) |

## Feature tour (11 pages)

The capstone app is mounted at `/` (the older MVP dashboard lives at `/mvp`).
Every page reads the same FastAPI + SQLite backend - nothing is mocked in the
UI.

| Page | Route | What it shows |
| --- | --- | --- |
| Energy Dashboard | `/` | live KPIs, 48 h + 30 d charts, peak demand, grid load, anomalies, recommendations, **monthly budget tracker**, LIVE badge (auto-refresh every 15 s) |
| Energy Analytics | `/analytics` | 30-day rollups, weekly totals, appliance breakdown |
| Appliances | `/appliances` | per-appliance today/week/month kWh + cost, live running state |
| **Live Control** | `/control` | ON/OFF switches per appliance driving a live voltage/power graph (voltage sags under load, `I = P / V·PF`) |
| AI Insights | `/ai` | forecast metrics (MAE/RMSE/R²), feature-importance explainability, anomaly table, recommendations |
| Forecast | `/forecast` | 24 h and 7 d forecast curves |
| Grid Monitor | `/grid` | demand level, dynamic tariff, carbon intensity, grid history |
| Energy History | `/history` | daily consumption/cost, CSV export |
| **Alerts** | `/alerts` | notification feed with severity filters, anomaly detection run, detected-anomaly table |
| Demo Mode | `/simulation` | 7-step runner: seed → simulate → inject anomaly → detect → forecast → recommend |
| System | `/system` | admin: users, homes, collections overview, service health |

A **notification bell** in the top menu bar polls `/alerts` and shows the live
alert count (red badge when critical/high alerts exist).

A floating **AI Energy Assistant** chatbot (bottom-right on every page) answers
questions in natural language — live usage, costs, per-appliance drill-down,
peak, anomalies, forecast, grid — with every number computed from the database
at ask-time (`backend/assistant.py`, `POST /assistant`). It can also run
anomaly detection, forecasts and recommendation generation on request, and
suggests follow-up questions after each answer.

### Live data (real-time meter)

`backend/live_meter.py` runs a background ticker (default every 15 s) that
samples every appliance switched on in Live Control, converts the draw into
interval energy with the same `P = V·I·PF` physics and persists one reading per
appliance. Today's daily aggregate is topped up in the same pass, so the
dashboard, history and analytics grow in real time while the demo runs.

- `GET  /api/capstone/live` - ticker status, switch totals, newest reading
- `POST /api/capstone/live/tick` - force one sample (demo button)
- `POST /api/capstone/live/start|stop` - pause/resume the ticker
- `LIVE_METER_TICK_SECONDS=0` disables it (used by tests)

## Documentation

- [docs/architecture.md](docs/architecture.md) — system architecture
- [docs/ai-model.md](docs/ai-model.md) — AI/ML methodology and metrics
- [docs/api.md](docs/api.md) — API reference
- [docs/database.md](docs/database.md) — database schema

## Key endpoints

Base: `/api/capstone` — see [docs/api.md](docs/api.md) for the full list.

```
GET  /energy/summary       POST /simulation/generate   POST /anomalies/detect
GET  /energy/hourly        POST /simulation/anomaly    POST /recommendations/generate
GET  /energy/daily         GET  /forecast              GET  /grid
GET  /energy/appliance     POST /forecast/run          POST /grid/simulate
GET  /energy/peak          GET  /anomalies             GET  /alerts
GET  /energy/export        GET  /recommendations       GET  /control
GET  /appliances           GET  /analytics/summary     POST /control/toggle
GET  /admin/overview       GET  /admin/homes           POST /control/reset
GET  /live                 POST /live/tick             POST /live/start
GET  /health               POST /live/stop             POST /demo/seed
POST /assistant
```

## Data pipeline (what happens on a request)

```
stored readings ─→ energy.py aggregations ─→ dashboard numbers
stored readings ─→ forecast_ai / anomaly  ─→ AI panels  ─→ recommendations
grid.simulate   ─→ demand level + price   ─→ tariff used in every cost figure
```

The backend also keeps a whole-home smart-meter simulator running (one reading
every 5 s) and a live-control simulator (`/control`) where toggling appliances
moves the house voltage with real physics (`V = 230 − 16·kW/8 kW`, `I = P/(V·PF)`).

## Engineering rules honoured

- No hardcoded dashboard numbers — every value flows from stored readings
  through `energy.py` physics (`P = V·I·PF`, `kWh = kW·h`, `cost = kWh·tariff`).
- No fake AI — forecasting trains a real Gradient-Boosting model per home and
  reports honest chronological hold-out MAE/RMSE/R²; anomalies come from a
  fitted Isolation Forest fused with hour-of-day z-scores, each carrying a
  data-derived explanation.
- Flexible-load "savings" are cost savings from shifting kWh off peak-price
  windows — energy savings are never claimed for pure load shifting.
- No empty dashboard — startup bootstrap guarantees current data exists.

## Known limitations

- SQLite stands in for Firestore; the schema maps 1:1 to the Firestore
  collections in the spec (swap the store layer).
- No authentication layer yet (demo mode); roles/users tables exist.
- Forecast is a per-hour Gradient-Boosting model (recursive multi-step),
  not a full SARIMA/prophet pipeline.
- The grid feed and the smart meter are simulated, not live utility/AMI feeds.

#   S m a r t H o m e - A I - E n e r g y - G r i d - O p t i m i z e r  
 