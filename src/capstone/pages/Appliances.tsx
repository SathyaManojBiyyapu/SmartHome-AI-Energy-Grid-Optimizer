import { useEffect, useState } from "react";
import { BarChart3, Plug, RefreshCw } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip,
  XAxis, YAxis } from "recharts";
import { capApi } from "../api";
import type { ApplianceRow, BreakdownPoint } from "../api";

export default function Appliances() {
  const [rows, setRows] = useState<ApplianceRow[]>([]);
  const [breakdown, setBreakdown] = useState<BreakdownPoint[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      setBusy(true);
      const [a, b] = await Promise.all([capApi.appliances(), capApi.appliance(30)]);
      setRows(a.appliances);
      setBreakdown(b.breakdown);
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
          <h1><Plug size={19} /> Appliances</h1>
          <p>Per-appliance metering: today / week / month consumption and cost</p>
        </div>
        <button className="csp-btn" onClick={load} disabled={busy}>
          <RefreshCw size={15} className={busy ? "spin" : ""} /> Refresh
        </button>
      </div>
      {error && <div className="csp-alert error">{error}</div>}

      <div className="csp-card">
        <table className="csp-table">
          <thead>
            <tr>
              <th>Appliance</th><th>Category</th><th>Rated power</th>
              <th>Status</th><th>Today</th><th>7 days</th><th>30 days</th>
              <th>Today's cost</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((a) => (
              <tr key={a.appliance_id}>
                <td><strong>{a.name}</strong></td>
                <td>{a.category}</td>
                <td>{a.rated_power_w} W</td>
                <td>{(a.live_on ?? a.status === "on")
                  ? "🟢 Running"
                  : "⚪ Off"}</td>
                <td>{a.today_kwh.toFixed(2)} kWh</td>
                <td>{a.week_kwh.toFixed(1)} kWh</td>
                <td>{a.month_kwh.toFixed(1)} kWh</td>
                <td>₹{a.today_cost.toFixed(2)}</td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr><td colSpan={8}>No appliances — seed the demo data first.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="csp-card">
        <h3><BarChart3 size={15} /> 30-day consumption by appliance (kWh)</h3>
        <div className="csp-chart">
          <ResponsiveContainer>
            <BarChart data={breakdown}>
              <CartesianGrid strokeDasharray="3 3" stroke="#263241" />
              <XAxis dataKey="name" stroke="#64748b" fontSize={11} />
              <YAxis stroke="#64748b" fontSize={11} />
              <Tooltip contentStyle={{ background: "#0f172a", border: "#263241" }} />
              <Bar dataKey="kwh" fill="#4ade80" radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
