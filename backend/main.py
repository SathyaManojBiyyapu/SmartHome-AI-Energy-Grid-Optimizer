"""FastAPI backend for the Smart-Home AI Energy Grid Optimizer (local MVP).

Endpoints
---------
GET  /                         service health
POST /api/login                demo login (user or guest)
GET  /api/current              current energy + stabilizer snapshot
GET  /api/history              historical energy readings
GET  /api/forecast             scikit-learn energy forecast
GET  /api/optimize             optimisation recommendations
GET  /api/stabilizer           current stabilizer reading
GET  /api/stabilizer/history   stabilizer history
GET  /api/appliances           home appliance states
POST /api/appliances/{id}/toggle   flip one appliance
GET/POST /api/auto-mode        auto mode (appliances follow load)
"""

import random
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

import database
import simulator
import bootstrap
import live_meter
from capstone_api import router as capstone_router
from forecast import forecast_hours, next_peak
from models import (
    Appliance,
    AutoMode,
    CurrentReading,
    ForecastPoint,
    HistoryPoint,
    LoginRequest,
    LoginResponse,
    OptimizeResponse,
    Recommendation,
    StabilizerReading,
)

PEAK_THRESHOLD_KW = 5.0
EVENING_PEAK_HOURS = (17, 22)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialise DB, seed history + stabilizer, start the live simulator.

    The capstone demo home (HOME-001) is bootstrapped here as well: if the
    stored appliance history is missing or older than a few hours it is seeded
    or gap-filled, and the AI layer (anomalies, forecast, recommendations) is
    regenerated - so the dashboard shows real numbers on the first request
    instead of zeros.
    """
    database.init_db()
    simulator.seed_history()
    simulator.backfill_stabilizer()
    try:
        report = bootstrap.ensure_demo_ready()
        message = report.get("action")
        extra = report.get("readings_inserted", 0)
        if message in ("seeded", "gap_filled"):
            print(f"[bootstrap] demo home {message}: {extra} readings inserted "
                  f"({report.get('gap_hours', 0)} h behind)")
        else:
            print("[bootstrap] demo home already current")
    except Exception as exc:                      # keep the API available
        print(f"[bootstrap] skipped ({type(exc).__name__}: {exc})")
    simulator.start_simulator()
    # Capstone live meter: appends real per-appliance readings every 15 s for
    # whatever is switched on in Live Control (set LIVE_METER_TICK_SECONDS=0
    # to disable).
    meter = live_meter.start()
    print(f"[live-meter] running={meter['running']} "
          f"tick={meter['tick_seconds']}s")
    yield
    live_meter.stop()
    simulator.stop_simulator()


app = FastAPI(
    title="Smart-Home AI Energy Grid Optimizer",
    description="Local MVP backend: smart-meter + stabilizer simulator, SQLite, ML forecast.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Capstone surface: dashboard, analytics, AI, grid, simulation endpoints.
app.include_router(capstone_router)


@app.get("/")
def root() -> dict:
    return {"status": "ok", "service": "smart-home-energy-optimizer"}


@app.post("/api/login", response_model=LoginResponse)
def login(req: LoginRequest) -> LoginResponse:
    """Simple demo login. Real auth comes later."""
    if req.username.strip() == "user@demo.com" and req.password == "demo123":
        return LoginResponse(name="Demo User", role="user", token="demo-token")
    if req.username.strip() in ("guest", "guest@demo.com"):
        return LoginResponse(name="Guest", role="guest", token="guest-token")
    raise HTTPException(status_code=401, detail="Invalid credentials")


@app.get("/api/current", response_model=CurrentReading)
def current() -> CurrentReading:
    latest = simulator.get_latest() or simulator.make_reading()
    stab = simulator.get_latest_stabilizer()
    if stab is None:
        stab = {
            "timestamp": latest["timestamp"],
            **simulator.stabilizer_reading(latest["power_kw"], random.Random()),
        }

    hour = datetime.now().hour
    in_evening_peak = EVENING_PEAK_HOURS[0] <= hour < EVENING_PEAK_HOURS[1]
    peak_warning = latest["power_kw"] >= PEAK_THRESHOLD_KW or (
        in_evening_peak and latest["power_kw"] >= 4.2
    )
    peak_message = (
        "Peak load detected. Turn off non-essential appliances or enable "
        "Auto mode to shed load automatically."
        if peak_warning
        else None
    )
    # make_reading() embeds stabilizer fields; avoid duplicate kwargs.
    latest = {
        k: v for k, v in latest.items()
        if k not in ("voltage_v", "current_a", "frequency_hz",
                     "load_pct", "status", "stabilizer_status")
    }
    return CurrentReading(
        **latest,
        peak_warning=peak_warning,
        peak_message=peak_message,
        voltage_v=stab["voltage_v"],
        current_a=stab["current_a"],
        frequency_hz=stab["frequency_hz"],
        load_pct=stab["load_pct"],
        stabilizer_status=stab["status"],
    )


@app.get("/api/history", response_model=list[HistoryPoint])
def history(
    hours: int = Query(default=24, ge=1, le=48),
) -> list[HistoryPoint]:
    """Historical readings bucketed at 15-minute resolution."""
    cutoff = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S")
    rows = database.fetch_since(cutoff)
    buckets: dict = {}
    for r in rows:
        ts = datetime.strptime(r["timestamp"], "%Y-%m-%dT%H:%M:%S")
        key = ts.replace(minute=(ts.minute // 15) * 15, second=0, microsecond=0)
        buckets[key] = r  # rows ascend, so the last row per bucket wins
    points = [buckets[key] for key in sorted(buckets)]
    return [
        HistoryPoint(
            timestamp=p["timestamp"],
            power_kw=p["power_kw"],
            solar_kw=p["solar_kw"],
            battery_pct=p["battery_pct"],
            grid_kw=p["grid_kw"],
        )
        for p in points
    ]


@app.get("/api/forecast", response_model=list[ForecastPoint])
def forecast(
    hours: int = Query(default=24, ge=1, le=48),
) -> list[ForecastPoint]:
    """scikit-learn forecast of home consumption for the next `hours` hours."""
    return [ForecastPoint(**point) for point in forecast_hours(hours)]


@app.get("/api/stabilizer", response_model=StabilizerReading)
def stabilizer() -> StabilizerReading:
    """Latest stabilizer reading (voltage, current, frequency, load)."""
    stab = simulator.get_latest_stabilizer()
    if stab is not None:
        return StabilizerReading(**stab)
    latest = simulator.get_latest() or simulator.make_reading()
    return StabilizerReading(
        timestamp=latest["timestamp"],
        **simulator.stabilizer_reading(latest["power_kw"], random.Random()),
    )


@app.get("/api/stabilizer/history", response_model=list[StabilizerReading])
def stabilizer_history(
    hours: int = Query(default=24, ge=1, le=48),
) -> list[StabilizerReading]:
    """Stabilizer history bucketed at 15-minute resolution."""
    cutoff = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S")
    rows = database.fetch_stabilizer_since(cutoff)
    buckets: dict = {}
    for r in rows:
        ts = datetime.strptime(r["timestamp"], "%Y-%m-%dT%H:%M:%S")
        key = ts.replace(minute=(ts.minute // 15) * 15, second=0, microsecond=0)
        buckets[key] = r
    return [StabilizerReading(**dict(buckets[key])) for key in sorted(buckets)]


@app.get("/api/appliances", response_model=list[Appliance])
def appliances() -> list[Appliance]:
    """Current state of every home appliance."""
    return [Appliance(**a) for a in simulator.get_appliances()]


@app.post("/api/appliances/{appliance_id}/toggle", response_model=Appliance)
def toggle_appliance(appliance_id: str) -> Appliance:
    """Flip one appliance on/off."""
    app = simulator.toggle_appliance(appliance_id)
    if app is None:
        raise HTTPException(status_code=404, detail="Appliance not found")
    return Appliance(**app)


@app.get("/api/auto-mode", response_model=AutoMode)
def auto_mode_get() -> AutoMode:
    return AutoMode(enabled=simulator.get_auto())


@app.post("/api/auto-mode", response_model=AutoMode)
def auto_mode_set(mode: AutoMode) -> AutoMode:
    simulator.set_auto(mode.enabled)
    return mode
# PART2B


@app.get("/api/optimize", response_model=OptimizeResponse)
def optimize() -> OptimizeResponse:
    """Optimisation recommendations based on forecast, load and appliances."""
    points = forecast_hours(24)
    peak = next_peak(points)
    latest = simulator.get_latest() or simulator.make_reading()
    stab = simulator.get_latest_stabilizer() or {}
    latest = {**latest, **stab}
    recommendations = _build_recommendations(points, peak, latest)

    peak_hour = int(peak["timestamp"][11:13]) if peak else None
    peak_kw = round(peak["power_kw"], 2) if peak else None
    return OptimizeResponse(
        generated_at=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        peak_hour=peak_hour,
        peak_expected_kw=peak_kw,
        recommendations=recommendations,
    )


def _build_recommendations(
    points: list[dict], peak: dict | None, latest: dict
) -> list[Recommendation]:
    recs: list[Recommendation] = []

    # 1. Cheapest window: 3 consecutive hours with the lowest average load.
    if len(points) >= 3:
        windows: dict[int, float] = {}
        for i in range(len(points) - 2):
            mean = (
                points[i]["power_kw"]
                + points[i + 1]["power_kw"]
                + points[i + 2]["power_kw"]
            ) / 3
            windows[int(points[i]["timestamp"][11:13])] = mean
        best_hour = min(windows, key=windows.get)
        end_hour = (best_hour + 3) % 24
        recs.append(
            Recommendation(
                type="appliance",
                title="Off-peak appliance window",
                message=(
                    f"Forecast grid demand is lowest around {best_hour:02d}:00-{end_hour:02d}:00. "
                    "Run the EV charger or washing machine then."
                ),
                priority="medium",
                estimated_savings_kwh=1.8,
            )
        )

    # 2. Forecast peak alert.
    if peak is not None:
        recs.append(
            Recommendation(
                type="peak",
                title="Forecast peak ahead",
                message=(
                    f"Consumption is forecast to peak at {int(peak['timestamp'][11:13]):02d}:00 "
                    f"(~{peak['power_kw']:.1f} kW). Auto mode will shed non-essential "
                    "appliances when the load climbs."
                ),
                priority="high",
            )
        )

    # 3. High load right now -> suggest shedding heavy appliances.
    load = latest.get("power_kw", 0.0)
    if load >= 4.8:
        on_heavy = [
            a for a in simulator.get_appliances()
            if not a["essential"] and a["on"]
        ]
        if on_heavy:
            names = ", ".join(a["name"] for a in on_heavy)
            recs.append(
                Recommendation(
                    type="appliance",
                    title="Reduce load now",
                    message=(
                        f"Current load is {load:.1f} kW. Switch off {names} "
                        "or enable Auto mode to shed load automatically."
                    ),
                    priority="high",
                    estimated_savings_kwh=round(
                        sum(a["power_kw"] for a in on_heavy), 1
                    ),
                )
            )

    # 4. Stabilizer stress warning.
    load_pct = latest.get("load_pct", 0.0)
    if load_pct >= 85:
        recs.append(
            Recommendation(
                type="peak",
                title="Stabilizer under load",
                message=(
                    f"Stabilizer is at {load_pct:.0f}% capacity. Reduce load to "
                    "protect the home's voltage and appliances."
                ),
                priority="high",
            )
        )

    # 5. Battery strategy based on current state.
    hour = datetime.now().hour
    in_evening_peak = EVENING_PEAK_HOURS[0] <= hour < EVENING_PEAK_HOURS[1]
    if latest.get("solar_kw", 0.0) > 1.0 and latest.get("battery_pct", 100) < 95:
        recs.append(
            Recommendation(
                type="battery",
                title="Charge battery from solar",
                message=(
                    "Solar output currently exceeds consumption. Charge the "
                    "battery instead of exporting the surplus."
                ),
                priority="medium",
                estimated_savings_kwh=2.4,
            )
        )
    elif latest.get("battery_pct", 0) > 40 and in_evening_peak:
        recs.append(
            Recommendation(
                type="battery",
                title="Use stored solar during peak",
                message=(
                    "Battery charge is available. Use it during the evening "
                    "peak to cut grid imports."
                ),
                priority="high",
            )
        )

    # 6. Solar export hint.
    if latest.get("solar_kw", 0.0) > 1.5 and latest.get("battery_pct", 0) >= 95:
        recs.append(
            Recommendation(
                type="solar",
                title="Export solar surplus",
                message=(
                    "Battery is full and solar is strong. Surplus is being "
                    "exported to the grid."
                ),
                priority="low",
            )
        )

    return recs