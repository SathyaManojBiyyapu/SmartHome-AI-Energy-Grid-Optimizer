import { useEffect, useState } from "react";
import {
  AlertTriangle, Beaker, Bell, Brain, Cpu, Database, Flame, Play, Sparkles,
} from "lucide-react";
import { capApi } from "../api";
import type { AlertRow } from "../api";

const SEV_DOT: Record<string, string> = {
  CRITICAL: "#f87171", HIGH: "#fb923c",
  MEDIUM: "#facc15", LOW: "#4ade80",
};

interface Step {
  label: string;
  icon: typeof Play;
  hint: string;
  run: () => Promise<unknown>;
}

const STEPS: Step[] = [
  {
    label: "1 · Seed 30 days of demo data",
    icon: Database,
    hint: "Realistic readings for 9 appliances incl. controlled anomalies",
    run: () => capApi.seedDemo(),
  },
  {
    label: "2 · Simulate smart meter (next hour)",
    icon: Sparkles,
    hint: "Generates one live hour of per-appliance readings",
    run: () => capApi.simulate("meter"),
  },
  {
    label: "3 · Simulate evening peak",
    icon: Flame,
    hint: "Forces the grid into HIGH_DEMAND pricing",
    run: () => capApi.simulateGrid("HIGH_DEMAND"),
  },
  {
    label: "4 · Create an appliance anomaly",
    icon: AlertTriangle,
    hint: "Injects a live AC over-consumption event",
    run: () => capApi.createAnomaly(),
  },
  {
    label: "5 · Run anomaly detection (AI)",
    icon: Brain,
    hint: "Isolation Forest + z-score over the last 30 days",
    run: () => capApi.detectAnomalies(),
  },
  {
    label: "6 · Run 24h forecast (AI)",
    icon: Cpu,
    hint: "Gradient-Boosting regression with MAE/RMSE/R² metrics",
    run: () => capApi.runForecast(24),
  },
  {
    label: "7 · Generate recommendations",
    icon: Beaker,
    hint: "Optimisation engine: load shifting + savings maths",
    run: () => capApi.generateRecommendations(),
  },
];

export default function Simulation() {
  const [done, setDone] = useState<Set<number>>(new Set());
  const [busy, setBusy] = useState<number | null>(null);
  const [log, setLog] = useState<string[]>([]);
  const [alerts, setAlerts] = useState<AlertRow[]>([]);
  const [error, setError] = useState<string | null>(null);

  async function run(step: Step, i: number) {
    try {
      setBusy(i);
      const r = await step.run();
      const detail =
        typeof r === "object" && r !== null
          ? Object.entries(r as Record<string, unknown>)
              .filter(([, v]) => typeof v === "number" || typeof v === "string")
              .slice(0, 3)
              .map(([k, v]) => `${k}: ${v}`)
              .join(", ")
          : String(r);
      setLog((l) => [`✅ ${step.label} — ${detail}`, ...l].slice(0, 12));
      setDone((d) => new Set(d).add(i));
      if (step.label.includes("anomaly") || step.label.includes("peak")) {
        const a = await capApi.alerts();
        setAlerts(a.alerts.slice(0, 8));
      }
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }

  async function runAll() {
    for (let i = 0; i < STEPS.length; i++) {
      await run(STEPS[i], i);
    }
  }

  useEffect(() => { void capApi.alerts().then((a) => setAlerts(a.alerts.slice(0, 8))); }, []);

  return (
    <div className="csp-page">
      <div className="csp-head">
        <div>
          <h1><Beaker size={19} /> Capstone Demo Mode</h1>
          <p>Run the full evaluation scenario: seed → peak → anomaly → forecast → savings</p>
        </div>
        <button className="csp-btn primary" onClick={runAll} disabled={busy !== null}>
          <Play size={15} /> Run full demo
        </button>
      </div>
      {error && <div className="csp-alert error">{error}</div>}

      <div className="csp-steps">
        {STEPS.map((s, i) => (
          <div key={s.label} className="csp-card step">
            <div>
              <strong>{s.label}</strong>
              <p className="muted">{s.hint}</p>
              {done.has(i) && <span className="csp-chip sev-low">done</span>}
            </div>
            <button className="csp-btn" onClick={() => void run(s, i)}
              disabled={busy !== null}>
              <s.icon size={15} /> {busy === i ? "Running…" : "Run"}
            </button>
          </div>
        ))}
      </div>

      {log.length > 0 && (
        <div className="csp-card">
          <h3>Action log</h3>
          {log.map((l, i) => <p key={i} className="muted log-line">{l}</p>)}
        </div>
      )}

      <div className="csp-card">
        <h3><Bell size={15} /> Alert feed</h3>
        {alerts.length === 0 && <p className="muted">No alerts yet.</p>}
        {alerts.map((a) => (
          <div key={a.id} className="csp-alert">
            <span className="dot" style={{ background: SEV_DOT[a.severity] ?? "#64748b" }} />
            <strong>{a.severity}</strong> · {a.message}
            <small className="muted"> ({a.created_at.slice(0, 16).replace("T", " ")})</small>
          </div>
        ))}
      </div>
    </div>
  );
}
