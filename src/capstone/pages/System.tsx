import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { capApi } from "../api";
import type { AlertRow, GridState } from "../api";

const LEVEL_COLOR: Record<string, string> = {
  LOW_DEMAND: "#4ade80", NORMAL: "#38bdf8",
  HIGH_DEMAND: "#fb923c", CRITICAL: "#f87171",
};

interface Overview {
  collections: Record<string, number>;
  forecast_runs: number;
  anomaly_count: number;
  latest_grid: GridState;
  recent_alerts: AlertRow[];
  checked_at: string;
}

interface UserRow {
  uid: string; name: string; email: string;
  role: string; home_id: string | null; created_at: string;
}

interface HomeRow {
  home_id: string; owner_id: string | null; location: string;
  electricity_provider: string; tariff_per_kwh: number;
  monthly_budget: number | null; appliance_count: number;
  reading_count: number;
}

export default function System() {
  const [ov, setOv] = useState<Overview | null>(null);
  const [users, setUsers] = useState<UserRow[]>([]);
  const [homes, setHomes] = useState<HomeRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      setBusy(true);
      const [o, u, h] = await Promise.all([
        capApi.adminOverview(), capApi.adminUsers(), capApi.adminHomes(),
      ]);
      setOv(o); setUsers(u.users); setHomes(h.homes);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { void load(); }, []);

  return (
    <div className="csp-page">
      <div className="csp-head">
        <div>
          <h1>System Monitoring (Admin)</h1>
          <p>Database statistics, registered users, homes and system health</p>
        </div>
        <button className="csp-btn" onClick={load} disabled={busy}>
          <RefreshCw size={15} className={busy ? "spin" : ""} /> Refresh
        </button>
      </div>
      {error && <div className="csp-alert error">{error}</div>}

      {ov && (
        <>
          <div className="csp-kpis">
            <div className="csp-card kpi">
              <span className="kpi-label">Status</span>
              <strong style={{ color: "#4ade80" }}>OK</strong>
              <small>checked {ov.checked_at.slice(11, 19)}</small>
            </div>
            <div className="csp-card kpi">
              <span className="kpi-label">Meter readings</span>
              <strong>{ov.collections.appliance_readings?.toLocaleString()}</strong>
              <small>{ov.collections.readings?.toLocaleString()} whole-home</small>
            </div>
            <div className="csp-card kpi">
              <span className="kpi-label">Forecast runs</span>
              <strong>{ov.forecast_runs}</strong>
              <small>{ov.collections.forecasts} stored rows</small>
            </div>
            <div className="csp-card kpi">
              <span className="kpi-label">Anomalies stored</span>
              <strong>{ov.anomaly_count}</strong>
              <small>{ov.collections.alerts} alerts raised</small>
            </div>
            <div className="csp-card kpi">
              <span className="kpi-label">Grid state</span>
              <strong style={{ color: LEVEL_COLOR[ov.latest_grid.demand_level] }}>
                {ov.latest_grid.demand_level.replace("_", " ")}
              </strong>
              <small>load {ov.latest_grid.grid_load}% · ₹{ov.latest_grid.electricity_price}/kWh</small>
            </div>
          </div>

          <div className="csp-card">
            <h3>Database Collections</h3>
            <table className="csp-table">
              <thead><tr><th>Collection</th><th>Rows</th></tr></thead>
              <tbody>
                {Object.entries(ov.collections).map(([k, v]) => (
                  <tr key={k}><td>{k}</td><td>{v.toLocaleString()}</td></tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="csp-card">
            <h3>Registered Users ({users.length})</h3>
            <table className="csp-table">
              <thead>
                <tr><th>Name</th><th>Email</th><th>Role</th><th>Home</th><th>Created</th></tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.uid}>
                    <td>{u.name}</td><td>{u.email}</td>
                    <td>{u.role}</td><td>{u.home_id ?? "—"}</td>
                    <td>{u.created_at.slice(0, 10)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="csp-card">
            <h3>Homes ({homes.length})</h3>
            <table className="csp-table">
              <thead>
                <tr><th>Home</th><th>Location</th><th>Provider</th>
                  <th>Tariff</th><th>Appliances</th><th>Readings</th></tr>
              </thead>
              <tbody>
                {homes.map((h) => (
                  <tr key={h.home_id}>
                    <td>{h.home_id}</td><td>{h.location}</td>
                    <td>{h.electricity_provider}</td>
                    <td>₹{h.tariff_per_kwh}/kWh</td>
                    <td>{h.appliance_count}</td>
                    <td>{h.reading_count.toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="csp-card">
            <h3>Recent Alerts</h3>
            {ov.recent_alerts.length === 0 && <p className="csp-note">No alerts.</p>}
            {ov.recent_alerts.map((a) => (
              <div key={a.id} className={`csp-item sev-${a.severity.toLowerCase()}`}>
                <strong>{a.severity} · {a.title}</strong>
                <span>{a.source} · {a.created_at}</span>
                <p>{a.message}</p>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
