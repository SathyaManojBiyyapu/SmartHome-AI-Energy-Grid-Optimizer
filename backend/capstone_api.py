"""Capstone API router: dashboard, analytics, AI endpoints, grid, demo mode.

Kept separate from the legacy MVP endpoints in ``main.py`` (which the existing
frontend uses) so both surfaces stay compatible. Mounted by ``main.py``.

Every number is derived from stored readings via ``energy.py`` calculations,
an actual scikit-learn model (``forecast_ai.py`` / ``anomaly.py``), or the
rule-based optimisation engine - never hardcoded.
"""

from __future__ import annotations

import calendar
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import anomaly
import assistant
import demo
import energy
import forecast_ai
import grid
import live_control
import live_meter
import store

router = APIRouter(prefix="/api/capstone")


class SimulationRequest(BaseModel):
    mode: str = Field(description="meter | hours24 | days7 | days30 | seed")
    home_id: str = demo.DEMO_HOME_ID


class GridSimulateRequest(BaseModel):
    level: str = Field(description="LOW_DEMAND | NORMAL | HIGH_DEMAND | CRITICAL")


class ControlToggleRequest(BaseModel):
    appliance_id: str = Field(description="appliance to switch on/off")


class AssistantRequest(BaseModel):
    message: str = Field(min_length=1, description="user chat message")
    home_id: str = demo.DEMO_HOME_ID



# ---------------------------------------------------------------------------
# Dashboard summary
# ---------------------------------------------------------------------------
def _tariff(home_id: str, state: dict) -> float:
    home = store.fetch_home(home_id)
    base = float(home["tariff_per_kwh"]) if home else 7.0
    # Dynamic tariff: grid condition price overrides the base when higher.
    return max(base, float(state.get("electricity_price", base)))


@router.get("/energy/summary")
def energy_summary(home_id: str = demo.DEMO_HOME_ID) -> dict:
    state = grid.current_state()
    tariff = _tariff(home_id, state)
    now = datetime.now()

    today_rows = [dict(r) for r in store.fetch_appliance_readings(
        home_id, since=now.strftime("%Y-%m-%dT00:00:00"))]
    today = energy.daily_consumption(today_rows)
    today_kwh = round(sum(p["kwh"] for p in today), 3)
    today_cost = round(energy.cost(today_kwh, tariff), 2)

    rows24 = [dict(r) for r in store.fetch_appliance_readings(
        home_id, since=energy.window_since(24))]
    peak = energy.peak_hour_analysis(rows24)
    peak_load_kw = round(peak["peak_kwh"], 3)

    fc = forecast_ai.latest_or_run(home_id, 24)
    predicted_tomorrow = round(sum(p["predicted_kwh"] for p in fc["points"]), 2)

    recs = store.fetch_recommendations(home_id)
    apps = store.fetch_appliances(home_id)
    # Month-to-date bill: sum of stored daily aggregates this calendar month.
    month_prefix = now.strftime("%Y-%m")
    month_rows = [dict(r) for r in store.fetch_daily_energy(
        home_id, since_date=month_prefix + "-01")]
    month_kwh = sum(float(r["total_kwh"]) for r in month_rows)
    month_cost = round(energy.cost(month_kwh, tariff), 2)
    home = store.fetch_home(home_id)
    budget = (float(home["monthly_budget"])
              if home is not None and home["monthly_budget"] is not None
              else None)
    days_in_month = calendar.monthrange(now.year, now.month)[1]
    days_elapsed = max(1, now.day)
    projected = round(month_cost / days_elapsed * days_in_month, 2)
    return {
        "home_id": home_id,
        "generated_at": now.strftime(energy.TS_FORMAT),
        "tariff": tariff,
        "tariff_per_kwh": tariff,
        "today_kwh": today_kwh,
        "today_cost": today_cost,
        "peak_load_kw": peak_load_kw,
        "peak_hour": peak["peak_hour"],
        "predicted_tomorrow_kwh": predicted_tomorrow,
        "forecast_confidence": fc["confidence"],
        "potential_savings_money": round(
            sum(float(r["estimated_saving_money"]) for r in recs), 2),
        "potential_savings_kwh": round(
            sum(float(r["estimated_saving_kwh"]) for r in recs), 2),
        "bill_month_estimate": month_cost,
        "month_kwh": round(month_kwh, 3),
        "monthly_budget": budget,
        "budget_used_pct": (round(100.0 * month_cost / budget, 1)
                            if budget else None),
        "projected_month_cost": projected,
        "projected_over_budget": (round(projected - budget, 2)
                                  if budget else None),
        "days_elapsed": days_elapsed,
        "days_in_month": days_in_month,
        "appliance_count": len(apps),
        "active_appliances": sum(1 for a in apps
                                 if live_control.is_on(a["appliance_id"])),
        "grid": state,
        "daily_7d": energy.daily_consumption([dict(r) for r in
            store.fetch_appliance_readings(home_id,
                                           since=energy.window_days(7))]),
        "recent_anomalies": [dict(a) for a in
                             store.fetch_anomalies(home_id, limit=5)],
        "recent_alerts": [dict(a) for a in store.fetch_alerts(home_id, limit=5)],
        "totals": store.db_stats(),
    }


# ---------------------------------------------------------------------------
# Energy analytics
# ---------------------------------------------------------------------------
@router.get("/energy/hourly")
def energy_hourly(hours: int = 24, home_id: str = demo.DEMO_HOME_ID) -> dict:
    hours = max(1, min(hours, 720))
    rows = [dict(r) for r in store.fetch_appliance_readings(
        home_id, since=energy.window_since(hours))]
    return {"hours": hours, "series": energy.hourly_consumption(rows)}


@router.get("/energy/daily")
def energy_daily(days: int = 30, home_id: str = demo.DEMO_HOME_ID) -> dict:
    days = max(1, min(days, 365))
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    daily = store.fetch_daily_energy(home_id, since_date=since)
    return {"days": days, "series": [dict(r) for r in daily]}


@router.get("/energy/appliance")
def energy_appliance(days: int = 7, home_id: str = demo.DEMO_HOME_ID) -> dict:
    days = max(1, min(days, 365))
    rows = [dict(r) for r in store.fetch_appliance_readings(
        home_id, since=energy.window_days(days))]
    breakdown = energy.appliance_consumption(rows)
    total = sum(b["kwh"] for b in breakdown) or 1.0
    apps = {a["appliance_id"]: dict(a)
            for a in (dict(r) for r in store.fetch_appliances(home_id))}
    for b in breakdown:
        b["share_pct"] = round(100.0 * b["kwh"] / total, 1)
        info = apps.get(b["appliance_id"], {})
        b["name"] = info.get("name", b["appliance_id"].title())
        b["category"] = info.get("category", "other")
    return {"days": days, "breakdown": breakdown}


@router.get("/energy/peak")
def energy_peak(days: int = 7, home_id: str = demo.DEMO_HOME_ID) -> dict:
    rows = [dict(r) for r in store.fetch_appliance_readings(
        home_id, since=energy.window_days(days))]
    peak = energy.peak_hour_analysis(rows)
    peak["contributions"] = energy.appliance_peak_contribution(
        rows, peak["peak_hour"] or 0)
    return peak


@router.get("/appliances")
def list_appliances(home_id: str = demo.DEMO_HOME_ID) -> dict:
    """Appliance catalogue enriched with today/week/month consumption + cost."""
    apps = [dict(a) for a in store.fetch_appliances(home_id)]
    state = grid.current_state()
    tariff = state["electricity_price"]
    windows = {
        "today": energy.window_days(1),
        "week": energy.window_days(7),
        "month": energy.window_days(30),
    }
    totals = {k: {} for k in windows}
    for key, since in windows.items():
        for r in store.fetch_appliance_readings(home_id, since=since):
            app = str(r["appliance_id"])
            totals[key][app] = totals[key].get(app, 0.0) + float(r["energy_kwh"])
    out = []
    for a in apps:
        aid = a["appliance_id"]
        today_k = totals["today"].get(aid, 0.0)
        out.append({
            **a,
            "live_on": live_control.is_on(aid),
            "today_kwh": round(today_k, 3),
            "today_cost": round(energy.cost(today_k, tariff), 2),
            "week_kwh": round(totals["week"].get(aid, 0.0), 3),
            "month_kwh": round(totals["month"].get(aid, 0.0), 3),
        })
    out.sort(key=lambda x: -x["month_kwh"])
    return {
        "home_id": home_id,
        "tariff": tariff,
        "grid_state": state["demand_level"],
        "appliances": out,
    }


@router.get("/analytics/summary")
def analytics_summary(days: int = 30, home_id: str = demo.DEMO_HOME_ID) -> dict:
    """Aggregated analytics bundle for the Energy Analytics page."""
    days = max(1, min(days, 365))
    rows = [dict(r) for r in store.fetch_appliance_readings(
        home_id, since=energy.window_days(days))]
    peak = energy.peak_hour_analysis(rows)
    breakdown = energy.appliance_consumption(rows)
    total = sum(b["kwh"] for b in breakdown)
    state = grid.current_state()
    tariff = state["electricity_price"]
    return {
        "days": days,
        "total_kwh": round(total, 2),
        "estimated_cost": round(energy.cost(total, tariff), 2),
        "hourly": energy.hourly_consumption(rows),
        "daily": energy.daily_consumption(rows),
        "weekly": energy.weekly_consumption(rows),
        "appliance_breakdown": breakdown,
        "peak": peak,
        "grid": state,
    }


@router.get("/energy/export")
def energy_export_csv(days: int = 30, home_id: str = demo.DEMO_HOME_ID) -> dict:
    days = max(1, min(days, 365))
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    daily = [dict(r) for r in store.fetch_daily_energy(home_id, since_date=since)]
    lines = ["date,total_kwh,estimated_cost,peak_kwh,peak_hour"]
    lines += [
        f"{d['date']},{d['total_kwh']},{d['estimated_cost']},"
        f"{d['peak_kwh']},{d['peak_hour']}" for d in daily
    ]
    return {"filename": f"energy_history_{days}d.csv", "csv": "\n".join(lines)}


# ---------------------------------------------------------------------------
# Recommendation / optimisation engine (rule-based on real data + prices)
# ---------------------------------------------------------------------------
FLEXIBLE = {"washing-machine", "water-heater", "dryer", "ev-charger"}
PEAK_WINDOW = (18, 22)


def generate_recommendations(home_id: str = demo.DEMO_HOME_ID) -> dict:
    state = grid.current_state()
    tariff = _tariff(home_id, state)
    rows = [dict(r) for r in store.fetch_appliance_readings(
        home_id, since=energy.window_days(7))]
    if not rows:
        raise HTTPException(400, "No readings yet - run a simulation first")

    recs: list[dict] = []
    now_str = datetime.now().strftime(energy.TS_FORMAT)

    # 1. Top consumer share.
    breakdown = energy.appliance_consumption(rows)
    total = sum(b["kwh"] for b in breakdown)
    if breakdown and total > 0:
        top = breakdown[0]
        name = energy.APPLIANCE_NAMES.get(top["appliance_id"],
                                          top["appliance_id"].title())
        recs.append({
            "title": f"{name} dominates household consumption",
            "description": (
                f"{name} used {top['kwh']:.1f} kWh over the last 7 days "
                f"({100.0 * top['kwh'] / total:.0f}% of total usage)."
            ),
            "category": "consumption",
            "appliance_id": top["appliance_id"],
            "priority": "high" if top["kwh"] / total > 0.35 else "medium",
            "estimated_saving_kwh": round(top["kwh"] * 0.1, 2),
            "estimated_saving_money": round(
                energy.cost(top["kwh"] * 0.1, tariff), 2),
            "created_at": now_str,
        })

    # 2. Peak window detection.
    peak = energy.peak_hour_analysis(rows)
    if peak["peak_hour"] is not None and 17 <= peak["peak_hour"] < 23:
        ph = peak["peak_hour"]
        recs.append({
            "title": "Peak demand detected in the evening",
            "description": (
                f"Household load peaks at {ph:02d}:00 ({peak['peak_kwh']:.2f} kWh "
                f"vs {peak['avg_kwh']:.2f} kWh hourly average)."
            ),
            "category": "peak",
            "priority": "high",
            "recommended_time": f"{ph:02d}:00",
            "estimated_saving_kwh": 0.0,
            "estimated_saving_money": 0.0,
            "created_at": now_str,
        })

    # 3. Flexible load shifting (cost, not energy, is saved).
    shift_kwh = 0.0
    for r in rows:
        ts = energy.parse_ts(str(r["timestamp"]))
        if (ts and PEAK_WINDOW[0] <= ts.hour < PEAK_WINDOW[1]
                and str(r["appliance_id"]) in FLEXIBLE):
            shift_kwh += float(r["energy_kwh"])
    if shift_kwh > 0:
        high_p = grid.price_for("HIGH_DEMAND")
        low_p = grid.price_for("LOW_DEMAND")
        shiftable = round(shift_kwh * 0.6, 2)
        money = round(energy.cost(shiftable, high_p - low_p), 2)
        recs.append({
            "title": "Shift flexible loads off the evening peak",
            "description": (
                f"Washing machine / water heater used {shift_kwh:.2f} kWh during "
                f"the {PEAK_WINDOW[0]:02d}:00-{PEAK_WINDOW[1]:02d}:00 window. "
                f"Moving ~{shiftable:.2f} kWh to the 10:00-16:00 low-demand "
                f"window saves about {money:.2f} per week at "
                f"{high_p:.0f}/kWh peak vs {low_p:.0f}/kWh off-peak."
            ),
            "category": "optimization",
            "appliance_id": "washing-machine",
            "priority": "high",
            "recommended_time": "10:00-16:00",
            "estimated_saving_kwh": 0.0,  # shifting saves cost, not energy
            "estimated_saving_money": money,
            "created_at": now_str,
        })

    # 4. Anomaly-driven advice.
    anomalies = store.fetch_anomalies(home_id, limit=10, resolved=0)
    if anomalies:
        a = dict(anomalies[0])
        excess = max(0.0, a["actual_usage"] - a["expected_usage"])
        recs.append({
            "title": "Appliance consuming above its normal pattern",
            "description": a["description"],
            "category": "anomaly",
            "appliance_id": a["appliance_id"],
            "priority": "high" if a["severity"] in ("HIGH", "CRITICAL") else "medium",
            "estimated_saving_kwh": round(excess, 3),
            "estimated_saving_money": round(energy.cost(excess, tariff), 2),
            "created_at": now_str,
        })

    # 5. Forecast vs 7-day average.
    fc = forecast_ai.latest_or_run(home_id, 24)
    pred_tomorrow = sum(p["predicted_kwh"] for p in fc["points"])
    daily = energy.daily_consumption(rows)
    avg7 = (sum(d["kwh"] for d in daily) / len(daily)) if daily else 0.0
    if avg7 > 0:
        diff_pct = 100.0 * (pred_tomorrow - avg7) / avg7
        recs.append({
            "title": "Tomorrow's forecast vs your weekly average",
            "description": (
                f"Tomorrow's predicted consumption is {pred_tomorrow:.1f} kWh, "
                f"{abs(diff_pct):.0f}% {'higher' if diff_pct >= 0 else 'lower'} "
                f"than your 7-day average of {avg7:.1f} kWh/day."
            ),
            "category": "forecast",
            "priority": "medium" if abs(diff_pct) < 15 else "high",
            "estimated_saving_kwh": 0.0,
            "estimated_saving_money": 0.0,
            "created_at": now_str,
        })

    inserted = store.insert_recommendations(home_id, recs)
    return {"generated_at": now_str, "count": inserted, "recommendations": recs}


# ---------------------------------------------------------------------------
# AI endpoints
# ---------------------------------------------------------------------------
@router.get("/forecast")
def get_forecast(horizon: int = 24, home_id: str = demo.DEMO_HOME_ID) -> dict:
    if horizon not in (1, 24, 168):
        raise HTTPException(400, "horizon must be 1, 24 or 168")
    return forecast_ai.latest_or_run(home_id, horizon)


@router.post("/forecast/run")
def run_forecast_ep(horizon: int = 24, home_id: str = demo.DEMO_HOME_ID) -> dict:
    if horizon not in (1, 24, 168):
        raise HTTPException(400, "horizon must be 1, 24 or 168")
    return forecast_ai.run_forecast(home_id, horizon)


@router.get("/anomalies")
def get_anomalies(limit: int = 50, home_id: str = demo.DEMO_HOME_ID) -> dict:
    rows = store.fetch_anomalies(home_id, limit=min(limit, 200))
    return {"count": len(rows), "anomalies": [dict(r) for r in rows]}


@router.post("/anomalies/detect")
def detect_anomalies_ep(home_id: str = demo.DEMO_HOME_ID) -> dict:
    return anomaly.detect_all(home_id)


@router.get("/recommendations")
def get_recommendations(home_id: str = demo.DEMO_HOME_ID) -> dict:
    rows = store.fetch_recommendations(home_id)
    return {"count": len(rows), "recommendations": [dict(r) for r in rows]}


@router.post("/recommendations/generate")
def recs_generate(home_id: str = demo.DEMO_HOME_ID) -> dict:
    return generate_recommendations(home_id)


@router.post("/assistant")
def assistant_ep(req: AssistantRequest) -> dict:
    """Conversational energy assistant.

    Rule-based intent matching over the live database: the reply, stat
    cards and follow-up suggestions are all derived from real readings -
    nothing is fabricated. Supports safe actions (run anomaly detection,
    run forecast, generate recommendations).
    """
    return assistant.answer(req.message, req.home_id)


# ---------------------------------------------------------------------------
# Live control: appliance ON/OFF switches + voltage response
# ---------------------------------------------------------------------------
@router.get("/control")
def control_state() -> dict:
    """Live control snapshot: switch states, instant power, voltage history."""
    return live_control.snapshot()


@router.post("/control/toggle")
def control_toggle(req: ControlToggleRequest) -> dict:
    try:
        return live_control.toggle(req.appliance_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/control/reset")
def control_reset() -> dict:
    """Restore the default switch state (fridge + fan on, rest off)."""
    live_control.reset()
    return live_control.snapshot()


# ---------------------------------------------------------------------------
# Live meter ticker (real-time data generation)
# ---------------------------------------------------------------------------
@router.get("/live")
def live_status() -> dict:
    """Ticker status + the newest persisted reading for the demo home."""
    latest = store.fetch_appliance_readings(
        demo.DEMO_HOME_ID, since=energy.window_since(1))
    newest = [dict(r) for r in latest][-1] if latest else None
    return {
        "meter": live_meter.status(),
        "switches": live_control.snapshot()["totals"],
        "latest_reading": newest,
    }


@router.post("/live/start")
def live_start() -> dict:
    return {"meter": live_meter.start()}


@router.post("/live/stop")
def live_stop() -> dict:
    return {"meter": live_meter.stop()}


@router.post("/live/tick")
def live_tick() -> dict:
    """Force one sample immediately (used by the demo 'Next sample' button)."""
    return live_meter.tick_once()


# ---------------------------------------------------------------------------
# Grid + alerts
# ---------------------------------------------------------------------------
@router.get("/grid")
def get_grid() -> dict:
    return {"current": grid.current_state(),
            "history": [dict(r) for r in store.fetch_grid_conditions(48)]}


@router.post("/grid/simulate")
def simulate_grid(req: GridSimulateRequest) -> dict:
    if req.level not in grid.LOAD_THRESHOLDS:
        raise HTTPException(400, f"level must be one of {list(grid.LOAD_THRESHOLDS)}")
    state = grid.current_state(force_level=req.level)
    return {"current": state,
            "history": [dict(r) for r in store.fetch_grid_conditions(48)]}


@router.get("/alerts")
def get_alerts(limit: int = 20, home_id: str = demo.DEMO_HOME_ID) -> dict:
    rows = store.fetch_alerts(home_id, limit=min(limit, 100))
    return {"count": len(rows), "alerts": [dict(r) for r in rows]}


# ---------------------------------------------------------------------------
# Simulation + demo mode
# ---------------------------------------------------------------------------
@router.post("/simulation/generate")
def simulation_generate(req: SimulationRequest) -> dict:
    modes = {
        "meter": lambda: demo.simulate_smart_meter(req.home_id, 1),
        "hours24": lambda: demo.simulate_smart_meter(req.home_id, 24),
        "days7": lambda: demo.simulate_smart_meter(req.home_id, 24 * 7),
        "days30": lambda: demo.seed_demo(req.home_id, 30),
        "seed": lambda: demo.seed_demo(req.home_id, 30),
    }
    if req.mode not in modes:
        raise HTTPException(400, f"mode must be one of {list(modes)}")
    result = modes[req.mode]()
    store.insert_alerts([{
        "home_id": req.home_id, "severity": "LOW", "title": "Simulation run",
        "message": f"Generated data ({req.mode}) for {req.home_id}.",
        "source": "simulation",
        "created_at": datetime.now().strftime(energy.TS_FORMAT),
    }])
    return result


@router.post("/simulation/anomaly")
def simulation_anomaly(home_id: str = demo.DEMO_HOME_ID,
                       appliance_id: str = "ac") -> dict:
    return demo.create_anomaly(home_id, appliance_id)


@router.post("/demo/seed")
def demo_seed(days: int = 30, home_id: str = demo.DEMO_HOME_ID) -> dict:
    days = max(7, min(days, 60))
    seeded = demo.seed_demo(home_id, days)
    grid.simulate_history(7)
    anomaly.detect_all(home_id)
    generate_recommendations(home_id)
    forecast_ai.run_forecast(home_id, 24)
    return {**seeded, "grid_history_hours": 168}


# ---------------------------------------------------------------------------
# Admin: users, homes, system overview
# ---------------------------------------------------------------------------
@router.get("/admin/users")
def admin_users() -> dict:
    users = [dict(u) for u in store.fetch_users()]
    return {"count": len(users), "users": users}


@router.get("/admin/homes")
def admin_homes() -> dict:
    homes = [dict(h) for h in store.fetch_homes()]
    for h in homes:
        h["appliance_count"] = len(store.fetch_appliances(h["home_id"]))
        h["reading_count"] = len(store.fetch_appliance_readings(h["home_id"]))
    return {"count": len(homes), "homes": homes}


@router.get("/admin/overview")
def admin_overview() -> dict:
    alerts = [dict(a) for a in store.fetch_alerts(limit=10)]
    return {
        "collections": store.db_stats(),
        "forecast_runs": store.count_forecasts(),
        "anomaly_count": store.count_anomalies(),
        "latest_grid": grid.current_state(),
        "recent_alerts": alerts,
        "checked_at": datetime.now().strftime(energy.TS_FORMAT),
    }


@router.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "smart-home-energy-optimizer",
        "version": "1.0.0",
        "collections": store.db_stats(),
        "forecast_runs": store.count_forecasts(),
        "latest_grid": grid.current_state()["demand_level"],
        "checked_at": datetime.now().strftime(energy.TS_FORMAT),
    }




