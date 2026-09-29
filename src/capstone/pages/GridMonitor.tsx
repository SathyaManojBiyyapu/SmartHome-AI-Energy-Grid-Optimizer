import { useEffect, useState } from "react";
import { Grid3X3, RefreshCw, Zap } from "lucide-react";
import {
  Area, AreaChart, CartesianGrid, ReferenceLine, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from "recharts";
import { capApi } from "../api";
import type { GridState } from "../api";

const LEVELS = ["LOW_DEMAND", "NORMAL", "HIGH_DEMAND", "CRITICAL"];
const LEVEL_COLOR: Record<string, string> = {
  LOW_DEMAND: "#4ade80", NORMAL: "#38bdf8",
  HIGH_DEMAND: "#fb923c", CRITICAL: "#f87171",
};
const THRESHOLDS: Record<string, number> = {
  LOW_DEMAND: 35, NORMAL: 65, HIGH_DEMAND: 85,
};

export default function GridMonitor() {
  const [current, setCurrent] = useState<GridState | null>(null);
  const [history, setHistory] = useState<GridState[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      setBusy("load");
      const g = await capApi.grid();
      setCurrent(g.current);
      setHistory(g.history.slice(-72).reverse());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }

  async function force(level: string) {
    try {
      setBusy(level);
      const r = await capApi.simulateGrid(level);
      setCurrent(r.current);
      const g = await capApi.grid();
      setHistory(g.history.slice(-72).reverse());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }

  useEffect(() => { void load(); }, []);

  const chart = [...history].reverse().map((g) => ({
    t: g.timestamp.slice(5, 16).replace("T", " "),
    load: g.grid_load,
    price: g.electricity_price,
  }));

  return (
    <div className="csp-page">
      <div className="csp-head">
        <div>
          <h1><Grid3X3 size={19} /> Grid Monitor</h1>
          <p>Simulated utility grid: demand level, load, dynamic price and carbon intensity</p>
        </div>
        <button className="csp-btn" onClick={load} disabled={busy === "load"}>
          <RefreshCw size={15} /> Refresh
        </button>
      </div>
      {error && <div className="csp-alert error">{error}</div>}

      {current && (
        <div className="csp-kpis">
          <div className="csp-kpi">
            <span className="kpi-label">Demand level</span>
            <strong style={{ color: LEVEL_COLOR[current.demand_level] }}>
              {current.demand_level.replace("_", " ")}
            </strong>
          </div>
          <div className="csp-kpi">
            <span className="kpi-label">Grid load</span>
            <strong>{current.grid_load}%</strong>
          </div>
          <div className="csp-kpi">
            <span className="kpi-label">Electricity price</span>
            <strong>₹{current.electricity_price.toFixed(2)}/kWh</strong>
          </div>
          <div className="csp-kpi">
            <span className="kpi-label">Carbon intensity</span>
            <strong>{current.carbon_intensity} gCO₂/kWh</strong>
          </div>
        </div>
      )}

      {current && <p className="muted">{current.status}</p>}

      <div className="csp-card">
        <h3><Zap size={15} /> Force a grid condition (demo)</h3>
        <div className="csp-actions">
          {LEVELS.map((l) => (
            <button key={l} className="csp-btn"
              style={{ borderColor: LEVEL_COLOR[l] }}
              onClick={() => void force(l)} disabled={busy === l}>
              {l.replace("_", " ")}
            </button>
          ))}
        </div>
      </div>

      <div className="csp-card">
        <h3>Grid load & price (last 72 records)</h3>
        <div className="csp-chart">
          <ResponsiveContainer>
            <AreaChart data={chart}>
              <CartesianGrid strokeDasharray="3 3" stroke="#263241" />
              <XAxis dataKey="t" stroke="#64748b" fontSize={10} interval={8} />
              <YAxis stroke="#64748b" fontSize={11} domain={[0, 100]} />
              <Tooltip contentStyle={{ background: "#0f172a", border: "#263241" }} />
              <ReferenceLine y={85} stroke="#f87171" strokeDasharray="4 4"
                label="critical" />
              <Area dataKey="load" name="load %" stroke="#fb923c"
                fill="#fb923c" fillOpacity={0.2} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
