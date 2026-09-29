import { useCallback, useEffect, useState } from "react";
import {
  Activity, Power, RefreshCw, RotateCcw, Zap,
} from "lucide-react";
import {
  CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from "recharts";
import { capApi } from "../api";
import type { ControlSnapshot } from "../api";

const POLL_MS = 2000;

function voltClass(v: number): string {
  if (v >= 226) return "ok";
  if (v >= 219) return "warn";
  return "danger";
}

export default function Control() {
  const [snap, setSnap] = useState<ControlSnapshot | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [live, setLive] = useState(true);

  const apply = useCallback((s: ControlSnapshot) => {
    setSnap(s);
    setError(null);
  }, []);

  const load = useCallback(async () => {
    try {
      apply(await capApi.control());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [apply]);

  const toggle = useCallback(async (id: string) => {
    try {
      setBusy(id);
      apply(await capApi.controlToggle(id));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }, [apply]);

  const reset = useCallback(async () => {
    try {
      setBusy("reset");
      apply(await capApi.controlReset());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }, [apply]);

  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    if (!live) return;
    const t = setInterval(() => { void load(); }, POLL_MS);
    return () => clearInterval(t);
  }, [live, load]);

  const totals = snap?.totals;
  const chart = (snap?.history ?? []).slice(-45);
  const vc = totals ? voltClass(totals.voltage_v) : "ok";

  return (
    <div className="csp-page">
      <div className="csp-head">
        <div>
          <h1><Power size={19} /> Live Control</h1>
          <p>Switch appliances on/off — the voltage graph reacts in real time
             (load sags the voltage, I = P / V·PF)</p>
        </div>
        <div className="csp-actions">
          <button className={`csp-btn ${live ? "ok" : ""}`}
                  onClick={() => setLive((l) => !l)}>
            <Activity size={15} /> {live ? "Live · 2s" : "Paused"}
          </button>
          <button className="csp-btn" onClick={() => void load()}>
            <RefreshCw size={15} /> Refresh
          </button>
          <button className="csp-btn warn" onClick={() => void reset()}
                  disabled={busy !== null}>
            <RotateCcw size={15} /> Reset switches
          </button>
        </div>
      </div>
      {error && <div className="csp-alert error">{error}</div>}

      <div className="csp-kpis">
        <div className="csp-card kpi">
          <span>Voltage now</span>
          <strong className={`v-${vc}`}>
            {totals ? `${totals.voltage_v.toFixed(1)} V` : "—"}
          </strong>
          <em className={`v-${vc}`}>{totals?.status ?? ""}</em>
        </div>
        <div className="csp-card kpi">
          <span>Total load</span>
          <strong>{totals ? `${totals.total_kw.toFixed(2)} kW` : "—"}</strong>
          <em>{totals ? `${(totals.total_kw * 1000).toFixed(0)} W drawn` : ""}</em>
        </div>
        <div className="csp-card kpi">
          <span>House current</span>
          <strong>{totals ? `${totals.total_a.toFixed(2)} A` : "—"}</strong>
          <em>{totals ? `at ${totals.voltage_v.toFixed(0)} V` : ""}</em>
        </div>
        <div className="csp-card kpi">
          <span>Appliances running</span>
          <strong>{totals ? `${totals.on_count} / ${snap?.appliances.length ?? 0}` : "—"}</strong>
          <em>switch them below</em>
        </div>
      </div>
      <div className="csp-card">
        <h3><Zap size={15} /> Live house voltage (230 V nominal — dips under load)</h3>
        <div className="csp-chart">
          <ResponsiveContainer>
            <LineChart data={chart}>
              <CartesianGrid strokeDasharray="3 3" stroke="#263241" />
              <XAxis dataKey="timestamp" stroke="#64748b" fontSize={11} tick={false} />
              <YAxis domain={[200, 240]} stroke="#64748b" fontSize={11} unit=" V" />
              <Tooltip contentStyle={{ background: "#0f172a", border: "#263241" }} />
              <ReferenceLine y={230} stroke="#4ade80" strokeDasharray="4 4"
                label={{ value: "230 V nominal", fill: "#4ade80", fontSize: 11 }} />
              <ReferenceLine y={219} stroke="#facc15" strokeDasharray="4 4" />
              <ReferenceLine y={215} stroke="#f87171" strokeDasharray="4 4" />
              <Line type="monotone" dataKey="voltage_v" stroke="#7cc9ff"
                strokeWidth={2} dot={false} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="csp-card">
        <h3><Activity size={15} /> Total power draw (kW)</h3>
        <div className="csp-chart">
          <ResponsiveContainer>
            <LineChart data={chart}>
              <CartesianGrid strokeDasharray="3 3" stroke="#263241" />
              <XAxis dataKey="timestamp" stroke="#64748b" fontSize={11} tick={false} />
              <YAxis stroke="#64748b" fontSize={11} unit=" kW" />
              <Tooltip contentStyle={{ background: "#0f172a", border: "#263241" }} />
              <Line type="stepAfter" dataKey="total_kw" stroke="#4ade80"
                strokeWidth={2} dot={false} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="csp-card">
        <h3><Power size={15} /> Appliance switches</h3>
        <div className="csp-ctl-grid">
          {(snap?.appliances ?? []).map((a) => (
            <div key={a.appliance_id} className={`csp-ctl-item ${a.on ? "on" : ""}`}>
              <div className="csp-ctl-info">
                <strong>{a.name}</strong>
                <span>{a.category} · rated {a.rated_power_w} W</span>
                <em>
                  {a.on
                    ? `drawing ${a.watts.toFixed(0)} W · ${a.current_a.toFixed(2)} A · PF ${a.power_factor}`
                    : "idle"}
                </em>
              </div>
              <button
                className={`csp-switch ${a.on ? "on" : ""}`}
                role="switch"
                aria-checked={a.on}
                aria-label={`Toggle ${a.name}`}
                disabled={busy !== null}
                onClick={() => void toggle(a.appliance_id)}
              >
                <span />
              </button>
            </div>
          ))}
          {(snap?.appliances.length ?? 0) === 0 && (
            <p className="csp-note">Loading appliances…</p>
          )}
        </div>
      </div>
    </div>
  );
}
