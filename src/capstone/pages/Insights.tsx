import { useEffect, useState } from "react";
import { Brain, Cpu, RefreshCw, ShieldAlert, Lightbulb } from "lucide-react";
import {
  CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis,
  YAxis,
} from "recharts";
import { capApi } from "../api";
import type {
  Anomaly, ForecastFeature, ForecastResponse, RecommendationRow,
} from "../api";

type Tab = "ai" | "forecast";

const SEV_CLASS: Record<string, string> = {
  LOW: "sev-low", MEDIUM: "sev-medium",
  HIGH: "sev-high", CRITICAL: "sev-critical",
};

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="csp-kpi">
      <span className="kpi-label">{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

export default function Insights({ tab }: { tab: Tab }) {
  const [fc, setFc] = useState<ForecastResponse | null>(null);
  const [fc7, setFc7] = useState<ForecastResponse | null>(null);
  const [anoms, setAnoms] = useState<Anomaly[]>([]);
  const [recs, setRecs] = useState<RecommendationRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      setBusy(true);
      const [f24, f168, a, r] = await Promise.all([
        capApi.forecast(24), capApi.forecast(168),
        capApi.anomalies(), capApi.recommendations(),
      ]);
      setFc(f24); setFc7(f168); setAnoms(a.anomalies); setRecs(r.recommendations);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function rerun(horizon: number) {
    try {
      setBusy(true);
      const f = await capApi.runForecast(horizon);
      if (horizon === 24) setFc(f); else setFc7(f);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { void load(); }, []);

  const fcData = (fc?.points ?? []).map((p) => ({
    t: p.timestamp.slice(11, 13) + ":00", kwh: p.predicted_kwh,
  }));
  const fc7Data = (fc7?.points ?? []).map((p) => ({
    t: p.timestamp.slice(5, 10), kwh: p.predicted_kwh,
  }));
  const m = fc?.metrics;
  const sevCounts = anoms.reduce<Record<string, number>>((acc, a) => {
    acc[a.severity] = (acc[a.severity] ?? 0) + 1;
    return acc;
  }, {});
  const affected = [...new Set(anoms.map((a) => a.appliance_id))];

  return (
    <div className="csp-page">
      <div className="csp-head">
        <div>
          <h1><Brain size={19} /> {tab === "ai" ? "AI Insights" : "Energy Forecast"}</h1>
          <p>Gradient-Boosting forecasting · Isolation-Forest anomaly detection · real metrics</p>
        </div>
        <div className="csp-actions">
          <button className="csp-btn" onClick={() => void rerun(24)} disabled={busy}>
            <Cpu size={15} /> Run 24h forecast
          </button>
          <button className="csp-btn" onClick={load} disabled={busy}>
            <RefreshCw size={15} className={busy ? "spin" : ""} /> Refresh
          </button>
        </div>
      </div>
      {error && <div className="csp-alert error">{error}</div>}

      {/* Model performance */}
      <div className="csp-kpis">
        <Metric label="Model" value={fc?.model ?? "—"} />
        <Metric label="MAE (kWh)" value={m?.mae != null ? m.mae.toFixed(3) : "—"} />
        <Metric label="RMSE (kWh)" value={m?.rmse != null ? m.rmse.toFixed(3) : "—"} />
        <Metric label="R² (hold-out)" value={m?.r2 != null ? m.r2.toFixed(3) : "—"} />
        <Metric label="Confidence"
          value={fc ? `${(fc.confidence * 100).toFixed(0)}%` : "—"} />
        <Metric label="Anomalies (30d)" value={String(anoms.length)} />
      </div>

      {/* Forecasts */}
      <div className="csp-grid2">
        <div className="csp-card">
          <h3>Next 24 hours (kWh predicted)</h3>
          <div className="csp-chart">
            <ResponsiveContainer>
              <LineChart data={fcData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#263241" />
                <XAxis dataKey="t" stroke="#64748b" fontSize={11} interval={2} />
                <YAxis stroke="#64748b" fontSize={11} />
                <Tooltip contentStyle={{ background: "#0f172a", border: "#263241" }} />
                <Line dataKey="kwh" stroke="#a78bfa" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="csp-card">
          <h3>Next 7 days (kWh predicted)</h3>
          <div className="csp-chart">
            <ResponsiveContainer>
              <LineChart data={fc7Data}>
                <CartesianGrid strokeDasharray="3 3" stroke="#263241" />
                <XAxis dataKey="t" stroke="#64748b" fontSize={10} />
                <YAxis stroke="#64748b" fontSize={11} />
                <Tooltip contentStyle={{ background: "#0f172a", border: "#263241" }} />
                <Line dataKey="kwh" stroke="#38bdf8" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Explainability + anomalies */}
      {fc && (() => {
        const e = typeof fc.explanation === "string"
          ? { summary: fc.explanation, top_features: [] as ForecastFeature[],
              avg_hourly_kwh: null as number | null,
              busiest_hour: null as number | null,
              n_training_points: null as number | null }
          : fc.explanation;
        const maxImp = Math.max(0.001, ...e.top_features.map((f) => f.importance));
        return (
          <div className="csp-card">
            <h3>Why these numbers? (model explainability)</h3>
            <p className="muted">{e.summary}</p>
            {e.top_features.length > 0 && (
              <div className="csp-feat-grid">
                {e.top_features.map((f) => (
                  <div key={f.feature} className="csp-feat">
                    <span className="csp-feat-name">
                      {f.feature.replace(/_/g, " ")}
                    </span>
                    <div className="csp-feat-bar">
                      <div style={{ width: `${(f.importance / maxImp) * 100}%` }} />
                    </div>
                    <em>{(f.importance * 100).toFixed(1)}%</em>
                  </div>
                ))}
              </div>
            )}
            <div className="csp-chips">
              {e.avg_hourly_kwh != null && (
                <span className="csp-chip">
                  avg {e.avg_hourly_kwh} kWh/h
                </span>
              )}
              {e.busiest_hour != null && (
                <span className="csp-chip">
                  peak hour {String(e.busiest_hour).padStart(2, "0")}:00
                </span>
              )}
              {e.n_training_points != null && (
                <span className="csp-chip">
                  {e.n_training_points} training points
                </span>
              )}
            </div>
          </div>
        );
      })()}

      <div className="csp-card">
        <h3><ShieldAlert size={15} /> Anomaly detection (Isolation Forest + z-score)</h3>
        <div className="csp-chips">
          {Object.entries(sevCounts).map(([sev, n]) => (
            <span key={sev} className={`csp-chip ${SEV_CLASS[sev] ?? ""}`}>
              {sev}: {n}
            </span>
          ))}
          {affected.length > 0 && (
            <span className="csp-chip">Affected: {affected.join(", ")}</span>
          )}
          {anoms.length === 0 && <span className="muted">No anomalies detected.</span>}
        </div>
        <table className="csp-table">
          <thead>
            <tr><th>Time</th><th>Appliance</th><th>Actual</th><th>Expected</th>
              <th>Score</th><th>Severity</th><th>Explanation</th></tr>
          </thead>
          <tbody>
            {anoms.slice(0, 12).map((a) => (
              <tr key={a.id}>
                <td>{a.timestamp.slice(5, 16).replace("T", " ")}</td>
                <td>{a.appliance_id}</td>
                <td>{a.actual_usage.toFixed(2)} kW</td>
                <td>{a.expected_usage.toFixed(2)} kW</td>
                <td>{a.anomaly_score.toFixed(2)}</td>
                <td><span className={`csp-chip ${SEV_CLASS[a.severity]}`}>{a.severity}</span></td>
                <td className="muted">{a.description}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Recommendations */}
      <div className="csp-card">
        <h3><Lightbulb size={15} /> AI recommendations</h3>
        {recs.length === 0 && (
          <p className="muted">No recommendations yet — run them from Demo Mode.</p>
        )}
        {recs.map((r) => (
          <div key={r.id} className="csp-rec">
            <strong>{r.title}</strong> <span className="csp-chip">{r.priority}</span>
            <p>{r.description}</p>
            {(r.estimated_saving_money > 0 || r.estimated_saving_kwh > 0) && (
              <em>saves ≈ ₹{r.estimated_saving_money.toFixed(2)}
                {r.estimated_saving_kwh > 0
                  ? ` · ${r.estimated_saving_kwh.toFixed(1)} kWh` : ""}</em>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
