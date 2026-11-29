"""AI module 3: conversational energy assistant (chatbot brain).

A rule-based NLU (intent + entity matching) wired directly to the home's
real data. Every reply is composed at ask-time from the same modules the
REST endpoints use - ``store`` / ``energy`` / ``grid`` / ``live_control``
/ ``anomaly`` / ``forecast_ai`` - so the bot can only ever quote numbers
that exist in the database, and says so honestly when it can't answer.

Design notes:
  * no external LLM and no fabricated content: replies are templated
    sentences filled with data-derived values
  * actions are supported and always safe: ``run anomaly detection``,
    ``run forecast`` and ``generate recommendations`` call the exact same
    engine functions the buttons on the AI pages use
  * appliance drill-down: mentioning an appliance by name/id (or a common
    alias such as "fridge") scopes the answer to that appliance
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

import anomaly
import demo
import energy
import forecast_ai
import grid
import live_control
import live_meter
import store

TS = energy.TS_FORMAT

DEFAULT_SUGGESTIONS = [
    "What's my current usage?",
    "Any anomalies?",
    "Bill this month?",
    "How can I save energy?",
]

# Common aliases users type instead of the catalogue names/ids.
SYNONYMS = {
    "ac": "ac",
    "air conditioner": "ac",
    "aircon": "ac",
    "fridge": "refrigerator",
    "geyser": "water-heater",
    "water heater": "water-heater",
    "tv": "television",
    "telly": "television",
    "pc": "computer",
    "laptop": "computer",
    "bulbs": "lights",
    "lamp": "lights",
    "laundry": "washing-machine",
}


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
def _rupee(x: float) -> str:
    return f"\u20b9{x:,.2f}"


def _kwh(x: float) -> str:
    return f"{x:.2f} kWh"


def _pct(x: float) -> str:
    return f"{x:.1f}%"


def _card(label: str, value: str, hint: str = "") -> dict:
    c = {"label": label, "value": value}
    if hint:
        c["hint"] = hint
    return c


def _short_ts(ts: str) -> str:
    dt = energy.parse_ts(ts)
    return dt.strftime("%d %b %H:%M") if dt else ts


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _has(text: str, *words: str) -> bool:
    return any(re.search(rf"\b{re.escape(w)}\b", text) for w in words)


# ---------------------------------------------------------------------------
# Data helpers (same recipes as the REST endpoints)
# ---------------------------------------------------------------------------
def _tariff() -> float:
    """Current effective tariff (dynamic grid price wins when higher)."""
    home = store.fetch_home(demo.DEMO_HOME_ID)
    base = float(home["tariff_per_kwh"]) if home else 7.0
    return max(base, float(grid.current_state().get("electricity_price", base)))


def _appliance_totals(home_id: str) -> dict[str, dict[str, float]]:
    """kWh per appliance id for the today/week/month windows."""
    spans = {
        "today": energy.window_days(1),
        "week": energy.window_days(7),
        "month": energy.window_days(30),
    }
    out = {a["appliance_id"]: {"today": 0.0, "week": 0.0, "month": 0.0}
           for a in store.fetch_appliances(home_id)}
    for key, since in spans.items():
        for r in store.fetch_appliance_readings(home_id, since=since):
            aid = str(r["appliance_id"])
            if aid in out:
                out[aid][key] += float(r["energy_kwh"])
    return out


def _find_appliance(text: str, home_id: str) -> dict | None:
    """Resolve a user-mentioned appliance via id, name or alias."""
    apps = [dict(a) for a in store.fetch_appliances(home_id)]
    by_id = {a["appliance_id"].lower(): a for a in apps}

    for alias, target in SYNONYMS.items():
        if _has(text, alias):
            hit = by_id.get(target)
            if hit is None:
                hit = next((a for a in apps
                            if target in a["appliance_id"].lower()), None)
            if hit is not None:
                return hit

    for a in apps:
        if _has(text, a["appliance_id"].lower()):
            return a
        name = a["name"].lower()
        if len(name) > 3 and name in text:
            return a
        first = name.split()[0] if name.split() else ""
        if len(first) > 3 and first in text:
            return a
    return None


def _home_totals(home_id: str) -> dict:
    """Today's kWh/cost + month-to-date cost and month-end projection."""
    tariff = _tariff()
    now = datetime.now()
    today_rows = [dict(r) for r in store.fetch_appliance_readings(
        home_id, since=now.strftime("%Y-%m-%dT00:00:00"))]
    today_kwh = round(sum(float(r["energy_kwh"]) for r in today_rows), 3)

    month_rows = [dict(r) for r in store.fetch_daily_energy(
        home_id, since_date=now.strftime("%Y-%m-01"))]
    month_kwh = sum(float(r["total_kwh"]) for r in month_rows)
    month_cost = round(energy.cost(month_kwh, tariff), 2)

    home = store.fetch_home(home_id)
    budget = (float(home["monthly_budget"])
              if home is not None and home["monthly_budget"] is not None
              else None)
    if now.month == 12:
        days_in_month = 31
    else:
        days_in_month = (datetime(now.year, now.month + 1, 1) -
                         timedelta(days=1)).day
    projected = round(month_cost / max(1, now.day) * days_in_month, 2)
    return {
        "tariff": tariff,
        "today_kwh": today_kwh,
        "today_cost": round(energy.cost(today_kwh, tariff), 2),
        "month_kwh": round(month_kwh, 3),
        "month_cost": month_cost,
        "budget": budget,
        "projected": projected,
        "day": now.day,
        "days_in_month": days_in_month,
    }


# ---------------------------------------------------------------------------
# Intent handlers - each returns {reply, cards, suggestions}
# ---------------------------------------------------------------------------
def _h_greeting(home_id: str) -> dict:
    return {
        "intent": "greeting",
        "reply": ("Hi! I'm the AI energy assistant for HOME-001.\n"
                  "I can answer questions about live usage, costs, appliances, "
                  "anomalies, the forecast and the grid - every number comes "
                  "straight from your meter data."),
        "cards": [],
        "suggestions": DEFAULT_SUGGESTIONS,
    }


def _h_help(home_id: str) -> dict:
    return {
        "intent": "help",
        "reply": (
            "Here's what I can do - all grounded in your meter data:\n"
            "\u2022 Live status - \"what's my current usage?\" / \"what's running right now?\"\n"
            "\u2022 Costs - \"how much have I spent today?\" / \"bill this month?\"\n"
            "\u2022 Appliances - \"how much does the AC use?\" / \"which appliance uses the most?\"\n"
            "\u2022 Peak - \"when is my peak hour?\"\n"
            "\u2022 Anomalies - \"any anomalies?\" or the action \"run anomaly detection\"\n"
            "\u2022 Forecast - \"what will tomorrow's consumption be?\" or \"run forecast\"\n"
            "\u2022 Grid - \"how is the grid doing?\" / \"what's the tariff?\"\n"
            "\u2022 Savings - \"how can I save energy?\" or \"generate recommendations\""
        ),
        "cards": [],
        "suggestions": DEFAULT_SUGGESTIONS,
    }


def _h_thanks(home_id: str) -> dict:
    return {
        "intent": "thanks",
        "reply": ("Anytime! Ask me anything else about HOME-001's energy - "
                  "I'm watching the meter live."),
        "cards": [],
        "suggestions": DEFAULT_SUGGESTIONS,
    }


def _h_live(home_id: str) -> dict:
    snap = live_control.snapshot()
    meter = live_meter.status()
    t = _home_totals(home_id)
    on_names = [a["name"] for a in snap["appliances"] if a["on"]]
    running = "running" if meter["running"] else "paused"
    line2 = (f"{len(on_names)} appliance(s) switched ON right now: "
             f"{', '.join(on_names)}." if on_names
             else "No appliances are switched ON at the moment.")
    return {
        "intent": "live",
        "reply": (
            f"Right now HOME-001 is drawing "
            f"{snap['totals']['total_kw']:.2f} kW "
            f"({snap['totals']['total_a']:.1f} A at "
            f"{snap['totals']['voltage_v']:.0f} V - "
            f"{snap['totals']['status']}).\n"
            f"{line2}\n"
            f"Today so far: {_kwh(t['today_kwh'])} "
            f"(\u2248 {_rupee(t['today_cost'])} at the current "
            f"{_rupee(t['tariff'])}/kWh tariff).\n"
            f"The live meter is {running}, sampling every "
            f"{meter['tick_seconds']}s."
        ),
        "cards": [
            _card("Instant power", f"{snap['totals']['total_kw']:.2f} kW",
                  snap["totals"]["status"]),
            _card("Voltage", f"{snap['totals']['voltage_v']:.0f} V",
                  f"{snap['totals']['total_a']:.1f} A"),
            _card("Today", _kwh(t["today_kwh"]), _rupee(t["today_cost"])),
            _card("Appliances ON", str(len(on_names)),
                  f"of {len(snap['appliances'])}"),
        ],
        "suggestions": ["What's running right now?", "Any anomalies?",
                        "Bill this month?", "How is the grid doing?"],
    }


def _h_devices(home_id: str) -> dict:
    snap = live_control.snapshot()
    on = [a for a in snap["appliances"] if a["on"]]
    if not on:
        body = "No appliances are switched ON right now."
    else:
        rows = "\n".join(
            f"\u2022 {a['name']} - {a['watts'] / 1000:.2f} kW "
            f"(rated {a['rated_power_w'] / 1000:g} kW, PF {a['power_factor']})"
            for a in on)
        body = (f"{len(on)} of {len(snap['appliances'])} appliances are ON:\n"
                f"{rows}\nTotal draw {snap['totals']['total_kw']:.2f} kW at "
                f"{snap['totals']['voltage_v']:.0f} V "
                f"({snap['totals']['status']}).")
    return {
        "intent": "devices",
        "reply": body,
        "cards": [_card("Total load", f"{snap['totals']['total_kw']:.2f} kW"),
                  _card("House current", f"{snap['totals']['total_a']:.1f} A"),
                  _card("Voltage", f"{snap['totals']['voltage_v']:.0f} V")],
        "suggestions": ["Which appliance uses the most?", "Any anomalies?",
                        "How can I save energy?"],
    }


def _h_cost(home_id: str) -> dict:
    t = _home_totals(home_id)
    if t["budget"]:
        over = t["projected"] - t["budget"]
        budget_line = (
            f"That projects to {_rupee(t['projected'])} by month end - "
            + (f"{_rupee(over)} OVER your {_rupee(t['budget'])} budget."
               if over > 0 else
               f"within your {_rupee(t['budget'])} budget "
               f"({over:+,.2f} projected)."))
    else:
        budget_line = (f"That projects to {_rupee(t['projected'])} by month end "
                       "(no monthly budget is set yet).")
    return {
        "intent": "cost",
        "reply": (
            f"Today: {_kwh(t['today_kwh'])} \u2248 {_rupee(t['today_cost'])} "
            f"at {_rupee(t['tariff'])}/kWh.\n"
            f"This month (day {t['day']}/{t['days_in_month']}): "
            f"{_kwh(t['month_kwh'])} \u2248 {_rupee(t['month_cost'])}.\n"
            f"{budget_line}"
        ),
        "cards": [
            _card("Today", _rupee(t["today_cost"]), _kwh(t["today_kwh"])),
            _card("Month so far", _rupee(t["month_cost"]),
                  _kwh(t["month_kwh"])),
            _card("Projected bill", _rupee(t["projected"]),
                  f"day {t['day']}/{t['days_in_month']}"),
        ],
        "suggestions": ["How can I save energy?",
                        "Which appliance uses the most?", "Any anomalies?"],
    }


def _h_top(home_id: str) -> dict:
    rows = [dict(r) for r in store.fetch_appliance_readings(
        home_id, since=energy.window_days(7))]
    breakdown = energy.appliance_consumption(rows)
    if not breakdown:
        return _fallback(home_id, "There isn't enough stored history yet "
                         "to rank appliances.")
    apps = {a["appliance_id"]: dict(a)
            for a in store.fetch_appliances(home_id)}
    total = sum(b["kwh"] for b in breakdown) or 1.0
    for b in breakdown:
        b["share_pct"] = round(100.0 * b["kwh"] / total, 1)
        b["name"] = apps.get(b["appliance_id"], {}).get(
            "name", b["appliance_id"].title())
    top = breakdown[:3]
    lines = "\n".join(
        f"{i}. {b['name']} - {_kwh(b['kwh'])} ({_pct(b['share_pct'])})"
        for i, b in enumerate(top, 1))
    tariff = _tariff()
    return {
        "intent": "top_appliance",
        "reply": (
            f"Top consumers over the last 7 days ({_kwh(total)} total):\n"
            f"{lines}\n"
            f"{top[0]['name']} alone is {_pct(top[0]['share_pct'])} of the "
            f"week's usage \u2248 {_rupee(energy.cost(top[0]['kwh'], tariff))}. "
            "Trimming it first gives the biggest win."
        ),
        "cards": [_card(b["name"], _kwh(b["kwh"]), _pct(b["share_pct"]))
                  for b in top],
        "suggestions": [f"How much does {top[0]['name'].lower()} use?",
                        "How can I save energy?", "When is my peak hour?"],
    }


def _h_appliance(app: dict, home_id: str) -> dict:
    totals = _appliance_totals(home_id)
    t = totals.get(app["appliance_id"],
                   {"today": 0.0, "week": 0.0, "month": 0.0})
    tariff = _tariff()
    week_kwh = t["week"]
    rows_all = [dict(r) for r in store.fetch_appliance_readings(
        home_id, since=energy.window_days(7))]
    total_week = sum(float(r["energy_kwh"]) for r in rows_all) or 1.0
    share = 100.0 * week_kwh / total_week
    on = live_control.is_on(app["appliance_id"])
    snap = live_control.snapshot()
    live_watts = next((a["watts"] for a in snap["appliances"]
                       if a["appliance_id"] == app["appliance_id"]), 0.0)
    state = (f"ON, drawing about {live_watts / 1000:.2f} kW"
             if on else "OFF")
    anoms = [dict(a) for a in store.fetch_anomalies(home_id, limit=200)
             if a["appliance_id"] == app["appliance_id"]]
    if anoms:
        anoms_line = (f"\nIt logged {len(anoms)} anomalies in the last 30 days "
                      f"- latest: [{anoms[0]['severity']}] "
                      f"{_short_ts(anoms[0]['timestamp'])}: "
                      f"{anoms[0]['description']}")
    else:
        anoms_line = "\nNo anomalies logged for it in the last 30 days."
    return {
        "intent": "appliance",
        "reply": (
            f"{app['name']} ({app['category']}, rated "
            f"{float(app['rated_power']):g} kW)\n"
            f"Today: {_kwh(t['today'])} \u2248 "
            f"{_rupee(energy.cost(t['today'], tariff))}\n"
            f"Last 7 days: {_kwh(week_kwh)} - {_pct(share)} of the home's "
            f"usage \u2248 {_rupee(energy.cost(week_kwh, tariff))}\n"
            f"Last 30 days: {_kwh(t['month'])}\n"
            f"Right now: {state}.{anoms_line}"
        ),
        "cards": [
            _card("Today", _kwh(t["today"]),
                  _rupee(energy.cost(t["today"], tariff))),
            _card("7 days", _kwh(week_kwh), _pct(share)),
            _card("Status", "ON" if on else "OFF"),
        ],
        "suggestions": ["Which appliance uses the most?", "Any anomalies?",
                        "Bill this month?"],
    }


def _h_peak(home_id: str) -> dict:
    rows = [dict(r) for r in store.fetch_appliance_readings(
        home_id, since=energy.window_days(7))]
    peak = energy.peak_hour_analysis(rows)
    if peak["peak_hour"] is None:
        return _fallback(home_id, "Not enough history yet for a peak analysis.")
    contrib = energy.appliance_peak_contribution(rows, peak["peak_hour"])
    apps = {a["appliance_id"]: dict(a) for a in store.fetch_appliances(home_id)}
    names = ", ".join(
        f"{apps.get(c['appliance_id'], {}).get('name', c['appliance_id'])} "
        f"{_pct(100.0 * c['kwh'] / (peak['peak_kwh'] or 1))}"
        for c in contrib[:3])
    return {
        "intent": "peak",
        "reply": (
            f"Over the last 7 days your busiest hour is "
            f"{peak['peak_hour']:02d}:00 - on average {_kwh(peak['peak_kwh'])} "
            f"that hour vs {_kwh(peak['avg_kwh'])} for a typical hour.\n"
            f"Main contributors at that hour: {names}.\n"
            f"Shifting flexible loads (washing machine, water heater) outside "
            f"{peak['peak_hour']:02d}:00-"
            f"{(peak['peak_hour'] + 1) % 24:02d}:00 flattens your demand "
            "curve and cuts the bill."
        ),
        "cards": [
            _card("Peak hour", f"{peak['peak_hour']:02d}:00",
                  _kwh(peak["peak_kwh"])),
            _card("Avg hour", _kwh(peak["avg_kwh"])),
            _card("Min hour", _kwh(peak["min_kwh"])),
        ],
        "suggestions": ["Which appliance uses the most?",
                        "How is the grid doing?", "How can I save energy?"],
    }


def _h_forecast(home_id: str) -> dict:
    fc = forecast_ai.latest_or_run(home_id, 24)
    tomorrow = sum(float(p["predicted_kwh"]) for p in fc["points"])
    expl = fc.get("explanation", {})
    busiest = expl.get("busiest_hour") if isinstance(expl, dict) else None
    busiest_kwh = (expl.get("busiest_hour_avg_kwh")
                   if isinstance(expl, dict) else None)
    m = fc.get("metrics") or {}
    metrics = (f"Model quality on hold-out data: MAE {m.get('mae', '-')} kWh, "
               f"R\u00b2 {m.get('r2', '-')}."
               if m.get("mae") is not None else "")
    busiest_line = (
        f"Busiest predicted hour: {busiest:02d}:00 at "
        f"{_kwh(busiest_kwh or 0)} - run flexible loads outside it.\n"
        if busiest is not None else "")
    return {
        "intent": "forecast",
        "reply": (
            f"The {fc.get('model', 'gradient-boosting')} model predicts "
            f"{_kwh(tomorrow)} for the next 24 h "
            f"(confidence {_pct(100.0 * float(fc.get('confidence', 0)))}).\n"
            f"{busiest_line}{metrics}"
        ),
        "cards": [
            _card("Next 24 h", _kwh(tomorrow),
                  _pct(100.0 * float(fc.get("confidence", 0))) + " confidence"),
            _card("Model", str(fc.get("model", "gradient_boosting_v1"))),
        ],
        "suggestions": ["Run forecast", "When is my peak hour?",
                        "Bill this month?"],
    }


def _h_run_forecast(home_id: str) -> dict:
    fc = forecast_ai.run_forecast(home_id, 24)
    tomorrow = sum(float(p["predicted_kwh"]) for p in fc["points"])
    m = fc.get("metrics") or {}
    tail = (f"(MAE {m['mae']} kWh, R\u00b2 {m['r2']})."
            if m.get("mae") is not None else ".")
    return {
        "intent": "run_forecast",
        "reply": (
            f"Fresh training run finished - the model re-learned from your "
            f"history and predicts {_kwh(tomorrow)} for the next 24 h {tail}"
        ),
        "cards": [_card("Next 24 h", _kwh(tomorrow)),
                  _card("Model", str(fc.get("model", "gradient_boosting_v1")))],
        "suggestions": ["What will tomorrow's consumption be?",
                        "How can I save energy?", "Any anomalies?"],
    }


def _h_anomalies(home_id: str) -> dict:
    anoms = [dict(a) for a in store.fetch_anomalies(home_id, limit=200)]
    if not anoms:
        return {
            "intent": "anomalies",
            "reply": ("No anomalies are on record yet. Ask me to "
                      "\"run anomaly detection\" and I'll scan the last "
                      "30 days of meter readings."),
            "cards": [],
            "suggestions": ["Run anomaly detection", "What's my current usage?"],
        }
    counts: dict[str, int] = {}
    for a in anoms:
        counts[a["severity"]] = counts.get(a["severity"], 0) + 1
    sev = " \u00b7 ".join(f"{s} {n}" for s, n in
                          sorted(counts.items(), key=lambda kv: -kv[1]))
    latest = "\n".join(
        f"\u2022 [{a['severity']}] {_short_ts(a['timestamp'])} - "
        f"{a['description'].split(' consumption')[0]} "
        f"(score {a['anomaly_score']:.2f})"
        for a in anoms[:3])
    worst = max(anoms, key=lambda a: a["anomaly_score"])
    return {
        "intent": "anomalies",
        "reply": (
            f"{len(anoms)} anomalies on record for the last 30 days - {sev}.\n"
            f"Most recent:\n{latest}\n"
            f"Highest-severity case: [{worst['severity']}] "
            f"{worst['description']} The full table is on the Alerts page."
        ),
        "cards": [
            _card("Total", str(len(anoms)), "last 30 days"),
            _card("HIGH / CRITICAL",
                  str(counts.get("HIGH", 0) + counts.get("CRITICAL", 0)),
                  "need attention"),
        ],
        "suggestions": ["Run anomaly detection", "How can I save energy?",
                        "What's my current usage?"],
    }


def _h_detect(home_id: str) -> dict:
    result = anomaly.detect_all(home_id)
    counts = result["severity_counts"]
    per_appliance = result["per_appliance"]
    top_app = (max(per_appliance, key=per_appliance.get)
               if per_appliance else "-")
    sev = " \u00b7 ".join(f"{s} {n}" for s, n in counts.items())
    extra = (f"Most affected appliance: {top_app} "
             f"({per_appliance[top_app]} anomalies). The Alerts page has the "
             "full table with explanations." if per_appliance else "")
    return {
        "intent": "run_detection",
        "reply": (
            f"Detection finished - Isolation Forest + z-score scanned the "
            f"last 30 days and flagged {result['total_anomalies']} anomalies "
            f"({sev}). {result['alerts_created']} HIGH/CRITICAL alerts were "
            f"raised.\n{extra}"
        ),
        "cards": [
            _card("Anomalies", str(result["total_anomalies"])),
            _card("Alerts", str(result["alerts_created"])),
            _card("Top appliance", top_app,
                  f"{per_appliance.get(top_app, 0)} flagged"),
        ],
        "suggestions": ["Any anomalies?", "How can I save energy?",
                        "What's my current usage?"],
    }


def _h_recommendations(home_id: str) -> dict:
    recs = [dict(r) for r in store.fetch_recommendations(home_id)]
    if not recs:
        return {
            "intent": "recommendations",
            "reply": ("No recommendations are stored yet. Ask me to "
                      "\"generate recommendations\" and I'll compute them "
                      "from your latest readings and grid prices."),
            "cards": [],
            "suggestions": ["Generate recommendations", "Any anomalies?"],
        }
    total_save = sum(float(r["estimated_saving_money"]) for r in recs)
    lines = "\n".join(
        f"\u2022 {r['title']} - {r['description']} "
        f"(saves \u2248 {_rupee(r['estimated_saving_money'])}"
        + (f" / {r['estimated_saving_kwh']:.1f} kWh"
           if r["estimated_saving_kwh"] else "") + ")"
        for r in recs[:3])
    return {
        "intent": "recommendations",
        "reply": (
            f"Your top saving actions right now "
            f"(combined \u2248 {_rupee(total_save)}/month):\n{lines}\n"
            "Full list with priorities is on the AI Insights page."
        ),
        "cards": [_card("Potential savings", _rupee(total_save), "per month")],
        "suggestions": ["Generate recommendations", "Bill this month?",
                        "Which appliance uses the most?"],
    }


def _h_generate_recs(home_id: str) -> dict:
    from capstone_api import generate_recommendations  # lazy: avoids import cycle
    out = generate_recommendations(home_id)
    return {
        "intent": "generate_recommendations",
        "reply": (f"Done - recomputed {out['count']} recommendations from the "
                  "latest readings and live grid prices. Here are the top "
                  "ones:"),
        "cards": [_card("Generated", str(out["count"]))],
        "suggestions": ["How can I save energy?", "Bill this month?"],
    }


def _h_grid(home_id: str) -> dict:
    state = grid.current_state()
    home = store.fetch_home(home_id)
    base = float(home["tariff_per_kwh"]) if home else 7.0
    advice = {
        "LOW_DEMAND": "Good window for flexible loads (laundry, water heating).",
        "NORMAL": "Normal conditions - no action needed.",
        "HIGH_DEMAND": "The grid is stressed - consider delaying heavy loads.",
        "CRITICAL": "Grid is critical and prices are peaking - shift heavy "
                    "loads to a LOW_DEMAND window to save money.",
    }.get(state["demand_level"], "")
    return {
        "intent": "grid",
        "reply": (
            f"Grid state: {state['demand_level']} - "
            f"load {state['grid_load']:.0f}% \u00b7 electricity "
            f"{_rupee(state['electricity_price'])}/kWh \u00b7 carbon "
            f"{state['carbon_intensity']:.0f} gCO2/kWh.\n"
            f"Your effective tariff right now: {_rupee(_tariff())}/kWh "
            f"(base {base:g}). {advice}"
        ),
        "cards": [
            _card("Demand", state["demand_level"].replace("_", " ").title(),
                  f"{state['grid_load']:.0f}% load"),
            _card("Price", _rupee(state["electricity_price"]) + "/kWh"),
            _card("Carbon", f"{state['carbon_intensity']:.0f} g/kWh"),
        ],
        "suggestions": ["When is my peak hour?", "Bill this month?",
                        "How can I save energy?"],
    }


def _fallback(home_id: str, prefix: str = "I didn't quite catch that.") -> dict:
    return {
        "intent": "fallback",
        "reply": (
            f"{prefix} I answer questions about your energy data - try:\n"
            "\u2022 \"What's my current usage?\"\n"
            "\u2022 \"How much does the AC use?\"\n"
            "\u2022 \"Any anomalies?\" or \"run anomaly detection\"\n"
            "\u2022 \"What will tomorrow's consumption be?\"\n"
            "\u2022 \"How is the grid doing?\""
        ),
        "cards": [],
        "suggestions": DEFAULT_SUGGESTIONS,
    }


# ---------------------------------------------------------------------------
# Intent router (ordered - most specific patterns first)
# ---------------------------------------------------------------------------
_GREETING = re.compile(
    r"^(hi|hello|hey|yo|namaste|good\s*(morning|afternoon|evening))\b")
_HELP = re.compile(
    r"\b(help|what can you do|commands|capabilities|options|guide)\b")
_THANKS = re.compile(r"\b(thanks|thank you|thx|great job|nice work)\b")
_RUN_DETECT = re.compile(
    r"\b(run|start|do|perform|scan|rescan|re-?scan|trigger|check|analyse|"
    r"analyze)\b[^.]*(\bdetect(ion)?\b|\banomal|\boutlier|\bspikes?\b)")
_RUN_FORECAST = re.compile(
    r"\b(run|re-?train|refresh|recompute|recalculate)\b[^.]*\b(forecast|"
    r"prediction|model)\b")
_GEN_RECS = re.compile(
    r"\b(generate|create|compute|make|recalculate|recompute|refresh)\b"
    r"[^.]*(recommend|suggestion|tip|advice|saving)")
_APPLIANCE_HINT = re.compile(
    r"\b(usage|use[sd]?|consum|cost|kwh|power|draw|energy|on|off|running|"
    r"status)\b")
_FORECAST = re.compile(
    r"\b(forecast|predict|prediction|tomorrow|next\s*(day|24|hours?)|"
    r"later today|expect)\b")
_ANOMALY = re.compile(
    r"\b(anomal[a-z]*|unusual|outlier[a-z]*|spikes?|weird|strange|abnormal|"
    r"suspicious)\b")
_RECS = re.compile(
    r"\b(save|saving|savings|recommend|recommendation|tips?|reduce|lower|"
    r"optimi[sz]e|efficient|advice)\b")
_GRID = re.compile(
    r"\b(grid|demand level?|load level|carbon|co2|tariff|price|outage|"
    r"blackout|power cut)\b")
_BILL = re.compile(
    r"\b(bill|budget|month|monthly|projection|spend|spent|cost|money|charge)\b")
_PEAK = re.compile(
    r"\b(peak|busiest|rush|when.*(high|most|max)|demand.*hour)\b")
_TOP = re.compile(
    r"\b(top|highest|most|biggest|main|dominant|breakdown|share|"
    r"distribution|which appliance|ranking|rank)\b")
_DEVICES = re.compile(
    r"\b(what('| i)?s (on|running)|which.*(on|running)|active (device|"
    r"appliance)|switched on|turned on|devices)\b")
_LIVE = re.compile(
    r"\b(now|current|right now|live|instant|moment|today|so far|usage|"
    r"power now|kwh)\b")


def answer(message: str, home_id: str = demo.DEMO_HOME_ID) -> dict:
    """Main entry point: one user message in, a data-grounded reply out."""
    text = _norm(message)

    if _GREETING.search(text):
        return _h_greeting(home_id)
    if _HELP.search(text) or text in ("?", "help"):
        return _h_help(home_id)
    if _THANKS.search(text):
        return _h_thanks(home_id)
    if _RUN_DETECT.search(text):
        return _h_detect(home_id)
    if _RUN_FORECAST.search(text):
        return _h_run_forecast(home_id)
    if _GEN_RECS.search(text):
        return _h_generate_recs(home_id)
    if _FORECAST.search(text):
        return _h_forecast(home_id)
    if _ANOMALY.search(text):
        return _h_anomalies(home_id)
    if _RECS.search(text):
        return _h_recommendations(home_id)
    if _GRID.search(text):
        return _h_grid(home_id)
    if _PEAK.search(text):
        return _h_peak(home_id)
    if _TOP.search(text):
        return _h_top(home_id)
    if _DEVICES.search(text):
        return _h_devices(home_id)

    app = _find_appliance(text, home_id)
    if app is not None:
        return _h_appliance(app, home_id)

    if _BILL.search(text):
        return _h_cost(home_id)
    if _LIVE.search(text):
        return _h_live(home_id)

    return _fallback(home_id)






