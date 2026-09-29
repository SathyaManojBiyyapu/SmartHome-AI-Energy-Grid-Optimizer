import { useEffect, useState } from "react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Line, LineChart,
  Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { AlertTriangle, Lightbulb, RefreshCw, Wallet } from "lucide-react";
import { capApi } from "../api";
import type {
  Anomaly, HourlyPoint, LiveStatus, PeakAnalysis, RecommendationRow, Summary,
} from "../api";

const PIE_COLORS = ["#4ade80", "#38bdf8", "#facc15", "#fb923c", "#f87171",
  "#a78bfa", "#34d399", "#f472b6", "#60a5fa"];

const LEVEL_COLOR: Record<string, string> = {
  LOW_DEMAND: "#4ade80", NORMAL: "#38bdf8",
  HIGH_DEMAND: "#fb923c", CRITICAL: "#f87171",
};

function hourOf(ts: string): string {
  return ts.slice(11, 13) + ":00";
}

export default function Dashboard({ analytics = false }: { analytics?: boolean }) {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [hourly, setHourly] = useState<HourlyPoint[]>([]);
  const [daily, setDaily] = useState<{ date: string; total_kwh: number }[]>([]);
  const [breakdown, setBreakdown] = useState<{ name: string; kwh: number }[]>([]);
  const [peak, setPeak] = useState<PeakAnalysis | null>(null);
  const [forecast, setForecast] = useState<{ timestamp: string; predicted_kwh: number }[]>([]);
  const [anomalies, setAnomalies] = useState<Anomaly[]>([]);
  const [recs, setRecs] = useState<RecommendationRow[]>([]);
  const [gridHistory, setGridHistory] = useState<{ timestamp: string; grid_load: number }[]>([]);
  const [live, setLive] = useState<LiveStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      setBusy(true);
      const [s, h, d, b, p, f, a, r, g, lv] = await Promise.all([
        capApi.summary(), capApi.hourly(48), capApi.daily(30),
        capApi.appliance(7), capApi.peak(7), capApi.forecast(24),
        capApi.anomalies(), capApi.recommendations(), capApi.grid(),
        capApi.live(),
      ]);
      setSummary(s); setHourly(h.series); setDaily(d.series);
      setBreakdown(b.breakdown.slice(0, 9)); setPeak(p);
      setForecast(f.points); setAnomalies(a.anomalies.slice(0, 6));
      setRecs(r.recommendations.slice(0, 5));
      setGridHistory(g.history.slice(-48).reverse());
      setLive(lv);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { void load(); }, []);

  // Live mode: the backend meter ticker appends real readings every 15 s, so
  // the dashboard refreshes itself to match.
  useEffect(() => {
    const t = setInterval(() => { void load(); }, 15000);
    return () => clearInterval(t);
  }, []);

  const dailyChart = daily.map((d) => ({
    date: d.date.slice(5),
    kwh: d.total_kwh,
  }));
  const fcChart = forecast.map((f) => ({
    hour: hourOf(f.timestamp), kwh: f.predicted_kwh,
  }));

  return (
    <div className="csp-page">
      <div className="csp-head">
        <div>
          <h1>{analytics ? "Energy Analytics" : "Energy Dashboard"}</h1>
          <p>Live consumption, cost, AI forecast and grid state — HOME-001</p>
        </div>
        <div className="csp-actions">
          <span className={`csp-live${live?.meter.running ? " on" : ""}`}>
            <span className="csp-live-dot" />
            {live?.meter.running
              ? `LIVE · ${live.meter.tick_seconds}s tick`
              : "meter paused"}
          </span>
          <button className="csp-btn" onClick={load} disabled={busy}>
            <RefreshCw size={15} className={busy ? "spin" : ""} /> Refresh
          </button>
        </div>
      </div>
      {error && <div className="csp-alert error">{error}</div>}

      {summary && (
        <div className="csp-kpis">
          <div className="csp-card kpi">
            <span className="kpi-label">Total consumption (30d)</span>
            <strong>{daily.reduce((t, d) => t + d.total_kwh, 0).toFixed(1)} kWh</strong>
            <small>avg {(daily.reduce((t, d) => t + d.total_kwh, 0) / (daily.length || 1)).toFixed(1)} kWh/day</small>
          </div>
          <div className="csp-card kpi">
            <span className="kpi-label">Today's cost</span>
            <strong>₹{summary.today_cost.toFixed(2)}</strong>
            <small>{summary.today_kwh.toFixed(1)} kWh @ ₹{summary.tariff}/kWh</small>
          </div>
          <div className="csp-card kpi">
            <span className="kpi-label">Peak load (24h)</span>
            <strong>{summary.peak_load_kw.toFixed(2)} kW</strong>
            <small>from hourly meter data</small>
          </div>
          <div className="csp-card kpi">
            <span className="kpi-label">Predicted tomorrow</span>
            <strong>{summary.predicted_tomorrow_kwh.toFixed(1)} kWh</strong>
            <small>confidence {(summary.forecast_confidence * 100).toFixed(0)}%</small>
          </div>
          <div className="csp-card kpi">
            <span className="kpi-label">Potential savings</span>
            <strong>₹{summary.potential_savings_money.toFixed(2)}</strong>
            <small>{summary.potential_savings_kwh.toFixed(1)} kWh/week identified</small>
          </div>
          <div className="csp-card kpi">
            <span className="kpi-label">Grid status</span>
            <strong style={{ color: LEVEL_COLOR[summary.grid.demand_level] }}>
              {summary.grid.demand_level.replace("_", " ")}
            </strong>
            <small>₹{summary.grid.electricity_price}/kWh · load {summary.grid.grid_load}%</small>
          </div>
        </div>
      )}

      {summary?.monthly_budget != null && (() => {
        const used = summary.budget_used_pct ?? 0;
        const over = (summary.projected_over_budget ?? 0) > 0;
        return (
          <div className="csp-card">
            <h3>
              <Wallet size={16} /> Monthly budget tracker —{" "}
              {summary.month_kwh.toFixed(1)} kWh this month
            </h3>
            <div className="csp-budget-bar">
              <div className={over ? "over" : ""}
                   style={{ width: `${Math.min(100, used)}%` }} />
            </div>
            <div className="csp-budget-stats">
              <span>Spent <b>₹{summary.bill_month_estimate.toFixed(0)}</b>
                {" "}of ₹{summary.monthly_budget.toFixed(0)}</span>
              <span>{used.toFixed(0)}% used · day {summary.days_elapsed}
                {" "}of {summary.days_in_month}</span>
              <span className={over ? "v-danger" : "v-ok"}>
                Projected ₹{summary.projected_month_cost.toFixed(0)}
                {summary.projected_over_budget != null
                  ? (over
                    ? ` — over budget by ₹${summary.projected_over_budget.toFixed(0)}`
                    : ` — ₹${Math.abs(summary.projected_over_budget).toFixed(0)} to spare`)
                  : ""}
              </span>
            </div>
          </div>
        );
      })()}

      <div className="csp-grid2">
        <div className="csp-card">
          <h3>Hourly Energy Consumption (48h)</h3>
          <div className="csp-chart">
            <ResponsiveContainer>
              <AreaChart data={hourly.map((h) => ({ t: hourOf(h.timestamp), kwh: h.kwh }))}>
                <CartesianGrid strokeDasharray="3 3" stroke="#263241" />
                <XAxis dataKey="t" stroke="#64748b" fontSize={11} interval={5} />
                <YAxis stroke="#64748b" fontSize={11} />
                <Tooltip contentStyle={{ background: "#0f172a", border: "#263241" }} />
                <Area dataKey="kwh" stroke="#4ade80" fill="#4ade80" fillOpacity={0.25} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="csp-card">
          <h3>Daily Consumption (30d)</h3>
          <div className="csp-chart">
            <ResponsiveContainer>
              <BarChart data={dailyChart}>
                <CartesianGrid strokeDasharray="3 3" stroke="#263241" />
                <XAxis dataKey="date" stroke="#64748b" fontSize={10} interval={4} />
                <YAxis stroke="#64748b" fontSize={11} />
                <Tooltip contentStyle={{ background: "#0f172a", border: "#263241" }} />
                <Bar dataKey="kwh" fill="#38bdf8" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="csp-grid2">
        <div className="csp-card">
          <h3>Appliance Consumption (7d)</h3>
          <div className="csp-chart">
            <ResponsiveContainer>
              <PieChart>
                <Pie data={breakdown} dataKey="kwh" nameKey="name"
                  outerRadius={95} label={(e: { name?: string }) => e.name ?? ""}>
                  {breakdown.map((_, i) => (
                    <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ background: "#0f172a", border: "#263241" }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="csp-card">
          <h3>Forecast — next 24h</h3>
          <div className="csp-chart">
            <ResponsiveContainer>
              <LineChart data={fcChart}>
                <CartesianGrid strokeDasharray="3 3" stroke="#263241" />
                <XAxis dataKey="hour" stroke="#64748b" fontSize={11} interval={3} />
                <YAxis stroke="#64748b" fontSize={11} />
                <Tooltip contentStyle={{ background: "#0f172a", border: "#263241" }} />
                <Line dataKey="kwh" name="Predicted kWh" stroke="#a78bfa" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="csp-grid2">
        <div className="csp-card">
          <h3>Peak Demand (7d) — {peak?.peak_hour != null ? `peak at ${String(peak.peak_hour).padStart(2, "0")}:00` : "—"}</h3>
          {peak && (
            <div className="csp-chart">
              <ResponsiveContainer>
                <BarChart data={peak.profile}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#263241" />
                  <XAxis dataKey="hour" stroke="#64748b" fontSize={11} />
                  <YAxis stroke="#64748b" fontSize={11} />
                  <Tooltip contentStyle={{ background: "#0f172a", border: "#263241" }} />
                  <Bar dataKey="kwh" radius={[3, 3, 0, 0]}>
                    {peak.profile.map((p, i) => (
                      <Cell key={i} fill={p.hour === peak.peak_hour ? "#fb923c" : "#334e68"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
          {peak && peak.contributions.length > 0 && (
            <p className="csp-note">
              Top contributors: {peak.contributions.slice(0, 3)
                .map((c) => `${c.name} ${c.share_pct}%`).join(", ")}
            </p>
          )}
        </div>
        <div className="csp-card">
          <h3>Grid Load (48h)</h3>
          <div className="csp-chart">
            <ResponsiveContainer>
              <AreaChart data={gridHistory.map((g) => ({
                t: g.timestamp.slice(11, 13) + ":00", load: g.grid_load,
              })).reverse()}>
                <CartesianGrid strokeDasharray="3 3" stroke="#263241" />
                <XAxis dataKey="t" stroke="#64748b" fontSize={11} interval={7} />
                <YAxis stroke="#64748b" fontSize={11} domain={[0, 100]} />
                <Tooltip contentStyle={{ background: "#0f172a", border: "#263241" }} />
                <Area dataKey="load" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="csp-grid2">
        <div className="csp-card">
          <h3><AlertTriangle size={16} /> Recent anomalies</h3>
          {anomalies.length === 0 && <p className="csp-note">No anomalies detected yet — run detection on the AI page.</p>}
          {anomalies.map((a, i) => (
            <div key={i} className={`csp-item sev-${a.severity.toLowerCase()}`}>
              <strong>{a.appliance_id.replace(/-/g, " ").toUpperCase()}</strong>
              <span>{new Date(a.timestamp).toLocaleString()}</span>
              <p>{a.description}</p>
              <em>score {a.anomaly_score.toFixed(2)} · {a.severity}</em>
            </div>
          ))}
        </div>
        <div className="csp-card">
          <h3><Lightbulb size={16} /> AI recommendations</h3>
          {recs.length === 0 && <p className="csp-note">No recommendations yet — generate them on the AI page.</p>}
          {recs.map((r, i) => (
            <div key={i} className={`csp-item prio-${r.priority}`}>
              <strong>{r.title}</strong>
              <p>{r.description}</p>
              {r.estimated_saving_money > 0 && (
                <em>saves ≈ ₹{r.estimated_saving_money.toFixed(2)}{r.estimated_saving_kwh > 0 ? ` · ${r.estimated_saving_kwh.toFixed(1)} kWh` : ""}</em>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
