import { useEffect, useState } from "react";
import {
  BellRing, RefreshCw, ShieldAlert, Zap,
} from "lucide-react";
import { capApi } from "../api";
import type { AlertRow, Anomaly } from "../api";

const SEV_CLASS: Record<string, string> = {
  LOW: "sev-low", MEDIUM: "sev-medium",
  HIGH: "sev-high", CRITICAL: "sev-critical",
};

const SEV_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"] as const;
type Sev = "ALL" | (typeof SEV_ORDER)[number];

export default function Alerts() {
  const [alerts, setAlerts] = useState<AlertRow[]>([]);
  const [anoms, setAnoms] = useState<Anomaly[]>([]);
  const [filter, setFilter] = useState<Sev>("ALL");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      setBusy(true);
      const [a, n] = await Promise.all([capApi.alerts(), capApi.anomalies()]);
      setAlerts(a.alerts);
      setAnoms(n.anomalies);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function detect() {
    try {
      setBusy(true);
      const r = await capApi.detectAnomalies();
      setMsg(`Detection finished — ${r.total_anomalies} anomalies on record.`);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { void load(); }, []);

  const counts = alerts.reduce<Record<string, number>>((acc, a) => {
    const k = (a.severity ?? "INFO").toUpperCase();
    acc[k] = (acc[k] ?? 0) + 1;
    return acc;
  }, {});
  const shown = filter === "ALL"
    ? alerts
    : alerts.filter((a) => (a.severity ?? "").toUpperCase() === filter);
  const critical = (counts.CRITICAL ?? 0) + (counts.HIGH ?? 0);

  return (
    <div className="csp-page">
      <div className="csp-head">
        <div>
          <h1><BellRing size={19} /> Alerts &amp; Notifications</h1>
          <p>Grid events, anomaly alerts and system notices stored for HOME-001</p>
        </div>
        <div className="csp-actions">
          <button className="csp-btn warn" onClick={() => void detect()} disabled={busy}>
            <ShieldAlert size={15} /> Run anomaly detection
          </button>
          <button className="csp-btn" onClick={() => void load()} disabled={busy}>
            <RefreshCw size={15} className={busy ? "spin" : ""} /> Refresh
          </button>
        </div>
      </div>
      {error && <div className="csp-alert error">{error}</div>}
      {msg && <div className="csp-alert ok">{msg}</div>}

      <div className="csp-kpis">
        <div className="csp-card kpi">
          <span>Open alerts</span>
          <strong>{alerts.length}</strong>
          <em>{critical} need attention</em>
        </div>
        <div className="csp-card kpi">
          <span>Critical / High</span>
          <strong className={critical > 0 ? "v-danger" : "v-ok"}>{critical}</strong>
          <em>severity-weighted</em>
        </div>
        <div className="csp-card kpi">
          <span>Anomalies on record</span>
          <strong>{anoms.length}</strong>
          <em>{[...new Set(anoms.map((a) => a.appliance_id))].length} appliances affected</em>
        </div>
        <div className="csp-card kpi">
          <span>Latest alert</span>
          <strong>
            {alerts.length ? alerts[0].created_at.slice(5, 16).replace("T", " ") : "—"}
          </strong>
          <em>{alerts.length ? alerts[0].source : "no alerts yet"}</em>
        </div>
      </div>
      <div className="csp-card">
        <h3><BellRing size={15} /> Notification feed</h3>
        <div className="csp-chips">
          <button className={`csp-chip${filter === "ALL" ? " active" : ""}`}
                  onClick={() => setFilter("ALL")}>
            ALL: {alerts.length}
          </button>
          {SEV_ORDER.map((s) => (
            <button key={s}
                    className={`csp-chip ${SEV_CLASS[s] ?? ""}${filter === s ? " active" : ""}`}
                    onClick={() => setFilter(s)}>
              {s}: {counts[s] ?? 0}
            </button>
          ))}
        </div>
        <div className="csp-feed">
          {shown.map((a) => (
            <div key={a.id} className="csp-item">
              <div className="csp-feed-head">
                <strong>{a.title}</strong>
                <span className={`csp-chip ${SEV_CLASS[(a.severity ?? "").toUpperCase()] ?? ""}`}>
                  {a.severity}
                </span>
              </div>
              <p>{a.message}</p>
              <em>{a.source} · {a.created_at.slice(0, 16).replace("T", " ")}
                {a.home_id ? ` · ${a.home_id}` : ""}</em>
            </div>
          ))}
          {shown.length === 0 && (
            <p className="csp-note">Nothing here — no alerts for this filter.</p>
          )}
        </div>
      </div>

      <div className="csp-card">
        <h3><Zap size={15} /> Detected anomalies (Isolation Forest + z-score)</h3>
        <table className="csp-table">
          <thead>
            <tr><th>Time</th><th>Appliance</th><th>Actual</th><th>Expected</th>
              <th>Score</th><th>Method</th><th>Severity</th></tr>
          </thead>
          <tbody>
            {anoms.slice(0, 15).map((a) => (
              <tr key={a.id}>
                <td>{a.timestamp.slice(5, 16).replace("T", " ")}</td>
                <td>{a.appliance_id}</td>
                <td>{a.actual_usage.toFixed(2)} kW</td>
                <td>{a.expected_usage.toFixed(2)} kW</td>
                <td>{a.anomaly_score.toFixed(2)}</td>
                <td>{a.method}</td>
                <td>
                  <span className={`csp-chip ${SEV_CLASS[a.severity] ?? ""}`}>
                    {a.severity}
                  </span>
                </td>
              </tr>
            ))}
            {anoms.length === 0 && (
              <tr><td colSpan={7}>No anomalies — run detection above.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
