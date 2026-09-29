import { useEffect, useState } from "react";
import { Activity, Download } from "lucide-react";
import {
  Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis,
  YAxis,
} from "recharts";
import { capApi } from "../api";
import type { BreakdownPoint, DailyPoint } from "../api";

type Range = 1 | 7 | 30;

export default function History() {
  const [days, setDays] = useState<Range>(30);
  const [series, setSeries] = useState<DailyPoint[]>([]);
  const [breakdown, setBreakdown] = useState<BreakdownPoint[]>([]);
  const [totals, setTotals] = useState({ kwh: 0, cost: 0 });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load(d: Range) {
    try {
      setBusy(true);
      const [dl, ap] = await Promise.all([capApi.daily(d), capApi.appliance(d)]);
      setSeries(dl.series);
      setBreakdown(ap.breakdown);
      const kwh = dl.series.reduce((t, s) => t + s.total_kwh, 0);
      const cost = dl.series.reduce((t, s) => t + s.estimated_cost, 0);
      setTotals({ kwh, cost });
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { void load(days); }, [days]);

  async function exportCsv() {
    try {
      const { filename, csv } = await capApi.exportCsv(days);
      const blob = new Blob([csv], { type: "text/csv" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  const chart = series.map((s) => ({
    date: s.date.slice(5), kwh: s.total_kwh, cost: s.estimated_cost,
  }));

  return (
    <div className="csp-page">
      <div className="csp-head">
        <div>
          <h1><Activity size={19} /> Energy History</h1>
          <p>Daily consumption, cost and appliance breakdown — computed from stored daily aggregates</p>
        </div>
        <div className="csp-actions">
          {([1, 7, 30] as Range[]).map((d) => (
            <button key={d}
              className={`csp-btn${days === d ? " primary" : ""}`}
              onClick={() => setDays(d)}>
              {d === 1 ? "Today" : `${d} days`}
            </button>
          ))}
          <button className="csp-btn" onClick={() => void exportCsv()}>
            <Download size={15} /> CSV
          </button>
        </div>
      </div>
      {error && <div className="csp-alert error">{error}</div>}

      <div className="csp-kpis">
        <div className="csp-kpi">
          <span className="kpi-label">Total ({days === 1 ? "today" : `${days}d`})</span>
          <strong>{totals.kwh.toFixed(1)} kWh</strong>
        </div>
        <div className="csp-kpi">
          <span className="kpi-label">Estimated cost</span>
          <strong>₹{totals.cost.toFixed(2)}</strong>
        </div>
        <div className="csp-kpi">
          <span className="kpi-label">Peak day</span>
          <strong>
            {series.length
              ? `${Math.max(...series.map((s) => s.total_kwh)).toFixed(1)} kWh`
              : "—"}
          </strong>
        </div>
      </div>

      <div className="csp-card">
        <h3>Consumption & cost</h3>
        <div className="csp-chart">
          <ResponsiveContainer>
            <AreaChart data={chart}>
              <CartesianGrid strokeDasharray="3 3" stroke="#263241" />
              <XAxis dataKey="date" stroke="#64748b" fontSize={10} />
              <YAxis stroke="#64748b" fontSize={11} />
              <Tooltip contentStyle={{ background: "#0f172a", border: "#263241" }} />
              <Area dataKey="kwh" name="kWh" stroke="#4ade80" fill="#4ade80" fillOpacity={0.25} />
              <Area dataKey="cost" name="₹" stroke="#facc15" fill="#facc15" fillOpacity={0.15} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="csp-card">
        <h3>Appliance breakdown for the selected window</h3>
        <table className="csp-table">
          <thead>
            <tr><th>Appliance</th><th>Consumption</th><th>Share</th></tr>
          </thead>
          <tbody>
            {breakdown.map((b) => (
              <tr key={b.appliance_id}>
                <td>{b.name}</td>
                <td>{b.kwh.toFixed(2)} kWh</td>
                <td>{b.share_pct}%</td>
              </tr>
            ))}
            {breakdown.length === 0 && (
              <tr><td colSpan={3}>No data in this window.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
