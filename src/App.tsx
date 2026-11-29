import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import {
  Activity,
  AirVent,
  AlertTriangle,
  BatteryCharging,
  Car,
  Droplets,
  Flame,
  Gauge,
  Lock,
  LogOut,
  Plug,
  Power,
  Refrigerator,
  Shield,
  Sparkles,
  Sun,
  User,
  WashingMachine,
  WifiOff,
  Zap,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "./api";
import type {
  Appliance,
  AutoMode,
  CurrentReading,
  ForecastPoint,
  HistoryPoint,
  LoginResponse,
  OptimizeResponse,
  Recommendation,
  StabilizerReading,
} from "./api";

const POLL_INTERVAL_MS = 5000;
const SESSION_KEY = "smarthome-session";

function hourLabel(iso: string): string {
  return `${iso.slice(11, 13)}:00`;
}

function formatKw(value: number): string {
  return `${value.toFixed(2)} kW`;
}

function Kpi({
  label,
  value,
  sub,
  icon,
  tone,
}: {
  label: string;
  value: string;
  sub: string;
  icon: ReactNode;
  tone?: "green" | "amber" | "blue";
}) {
  return (
    <div className={`kpi card tone-${tone ?? "green"}`}>
      <div className="kpi-text">
        <span className="kpi-label">{label}</span>
        <strong>{value}</strong>
        <small>{sub}</small>
      </div>
      <div className="kpi-icon">{icon}</div>
    </div>
  );
}

function applianceIcon(id: string) {
  switch (id) {
    case "refrigerator":
      return <Refrigerator size={18} />;
    case "living-ac":
    case "bedroom-ac":
      return <AirVent size={18} />;
    case "water-heater":
      return <Flame size={18} />;
    case "ev-charger":
      return <Car size={18} />;
    case "washing-machine":
      return <WashingMachine size={18} />;
    case "water-pump":
      return <Droplets size={18} />;
    default:
      return <Power size={18} />;
  }
}

function Login({ onLogin }: { onLogin: (session: LoginResponse) => void }) {
  const [username, setUsername] = useState("user@demo.com");
  const [password, setPassword] = useState("demo123");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (user: string, pass: string) => {
    setBusy(true);
    setError(null);
    try {
      const session = await api.login({ username: user, password: pass });
      onLogin(session);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Login failed — is the backend running?",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-panel">
        <div className="login-brand">
          <span className="brand-icon">
            <Zap size={26} />
          </span>
          <span>
            <b>SmartHome AI</b>
            <small>Energy Grid Optimizer</small>
          </span>
        </div>
        <h1>Optimize every watt.</h1>
        <p>
          Live smart-meter dashboard with solar, battery, stabilizer readings
          and AI-driven appliance control.
        </p>
        <div className="login-features">
          <span>
            <Activity size={16} /> Live readings every 5s
          </span>
          <span>
            <Shield size={16} /> Voltage stabilizer monitor
          </span>
          <span>
            <Sparkles size={16} /> AI forecasts & tips
          </span>
        </div>
      </div>

      <div className="login-form-side">
        <form
          className="login-form"
          onSubmit={(e) => {
            e.preventDefault();
            void submit(username, password);
          }}
        >
          <h2>Welcome back</h2>
          <p className="login-hint">Sign in to your energy dashboard.</p>

          <label>
            Email
            <input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="user@demo.com"
              autoComplete="username"
            />
          </label>
          <label>
            Password
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              autoComplete="current-password"
            />
          </label>

          {error !== null && <p className="login-error">{error}</p>}

          <button className="btn primary" disabled={busy}>
            <Lock size={16} /> {busy ? "Signing in…" : "Sign In"}
          </button>

          <div className="login-divider">
            <span>or</span>
          </div>

          <button
            type="button"
            className="btn ghost"
            disabled={busy}
            onClick={() => void submit("guest", "guest")}
          >
            <User size={16} /> Continue as Guest
          </button>

          <small className="demo-credentials">
            Demo user: user@demo.com · demo123
            <br />
            Guest: one click, read-only preview
          </small>
        </form>
      </div>
    </div>
  );
}
export default function App() {
  const [session, setSession] = useState<LoginResponse | null>(() => {
    try {
      const raw = localStorage.getItem(SESSION_KEY);
      return raw ? (JSON.parse(raw) as LoginResponse) : null;
    } catch {
      return null;
    }
  });

  useEffect(() => {
    if (session === null) {
      localStorage.removeItem(SESSION_KEY);
    } else {
      localStorage.setItem(SESSION_KEY, JSON.stringify(session));
    }
  }, [session]);

  if (session === null) {
    return <Login onLogin={setSession} />;
  }
  return <Dashboard session={session} onLogout={() => setSession(null)} />;
}

function Dashboard({
  session,
  onLogout,
}: {
  session: LoginResponse;
  onLogout: () => void;
}) {
  const isGuest = session.role === "guest";

  const [current, setCurrent] = useState<CurrentReading | null>(null);
  const [history, setHistory] = useState<HistoryPoint[]>([]);
  const [forecast, setForecast] = useState<ForecastPoint[]>([]);
  const [optimize, setOptimize] = useState<OptimizeResponse | null>(null);
  const [stabHistory, setStabHistory] = useState<StabilizerReading[]>([]);
  const [appliances, setAppliances] = useState<Appliance[]>([]);
  const [autoMode, setAutoMode] = useState<AutoMode>({ enabled: true });
  const [toggling, setToggling] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<string>("—");

  const load = async (): Promise<void> => {
    try {
      const [c, h, f, o, sh, apps, auto] = await Promise.all([
        api.current(),
        api.history(24),
        api.forecast(24),
        api.optimize(),
        api.stabilizerHistory(24),
        api.appliances(),
        api.autoMode(),
      ]);
      setCurrent(c);
      setHistory(h);
      setForecast(f);
      setOptimize(o);
      setStabHistory(sh);
      setAppliances(apps);
      setAutoMode(auto);
      setLastUpdated(new Date().toLocaleTimeString());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cannot reach the backend");
    }
  };

  useEffect(() => {
    load();
    const id = window.setInterval(load, POLL_INTERVAL_MS);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleToggle = async (app: Appliance): Promise<void> => {
    if (isGuest) return; // guest mode is read-only
    setToggling(app.id);
    setAppliances((prev) =>
      prev.map((a) => (a.id === app.id ? { ...a, on: !a.on } : a)),
    );
    try {
      await api.toggleAppliance(app.id);
      const [c, h, apps] = await Promise.all([
        api.current(),
        api.history(24),
        api.appliances(),
      ]);
      setCurrent(c);
      setHistory(h);
      setAppliances(apps);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Toggle failed");
      setAppliances((prev) => prev.map((a) => a.id === app.id ? { ...a, on: a.on } : a));
    } finally {
      setToggling(null);
    }
  };

  const handleAuto = async (next: boolean): Promise<void> => {
    if (isGuest) return;
    setAutoMode({ enabled: next });
    try {
      const mode = await api.setAutoMode(next);
      setAutoMode(mode);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Auto mode update failed");
    }
  };

  const historyData = history.map((p) => ({
    time: hourLabel(p.timestamp),
    power: p.power_kw,
    solar: p.solar_kw,
  }));
  const forecastData = forecast.map((p) => ({
    time: hourLabel(p.timestamp),
    forecast: p.power_kw,
  }));
  const stabData = stabHistory.map((s) => ({
    time: hourLabel(s.timestamp),
    voltage: s.voltage_v,
    load: s.load_pct,
  }));

  const gridTone: "green" | "amber" =
    current !== null && current.grid_kw < 0 ? "green" : "amber";
  const gridText =
    current === null
      ? "Waiting for data…"
      : current.grid_kw >= 0
        ? `Importing ${formatKw(current.grid_kw)}`
        : `Exporting ${formatKw(Math.abs(current.grid_kw))}`;
  const stabStatusClass =
    current === null
      ? "normal"
      : current.stabilizer_status === "NORMAL"
        ? "normal"
        : current.stabilizer_status === "HIGH LOAD"
          ? "high"
          : "danger";

  return (
    <div className="app">
      <header>
        <div className="brand">
          <Zap size={20} />
          <span>SmartHome AI Energy Optimizer</span>
        </div>
        <div className="header-right">
          <span className="status-dot" />
          <span className="last-updated">Updated {lastUpdated}</span>
          <span className={`role-chip ${isGuest ? "guest" : "user"}`}>
            {isGuest ? "Guest" : session.name}
          </span>
          {!isGuest && (
            <button className="icon-btn" title="Sign out" onClick={onLogout}>
              <LogOut size={16} />
            </button>
          )}
        </div>
      </header>
      <main>
        <section className="title">
          <h1>Energy Dashboard</h1>
          <p>
            Live smart-meter data · solar · battery · stabilizer · AI appliance
            control
          </p>
        </section>

        {isGuest && (
          <div className="banner guest">
            <User size={18} />
            <div>
              <b>Guest mode</b>
              <span>
                You are viewing a read-only preview. Sign in as user@demo.com /
                demo123 to control appliances & auto mode.
              </span>
            </div>
          </div>
        )}

        {error !== null && (
          <div className="banner error">
            <WifiOff size={18} />
            <div>
              <b>Backend unreachable</b>
              <span>
                {error} — is uvicorn running on http://127.0.0.1:8000?
              </span>
            </div>
          </div>
        )}
        {current !== null && (current.peak_warning || current.peak_message) && (
          <div className="banner warn">
            <AlertTriangle size={18} />
            <div>
              <b>Peak warning</b>
              <span>{current.peak_message ?? "High demand detected."}</span>
            </div>
          </div>
        )}
        {current !== null && !current.peak_warning && !isGuest && (
          <div className="banner ok">
            <Activity size={18} />
            <div>
              <b>All clear</b>
              <span>No peak risk right now. Auto mode is managing load.</span>
            </div>
          </div>
        )}

        <section className="kpi-grid">
          <Kpi
            label="Current Power"
            value={current ? formatKw(current.power_kw) : "—"}
            sub={current ? `Real-time load at ${hourLabel(current.timestamp)}` : "Waiting for data…"}
            icon={<Zap size={22} />}
          />
          <Kpi
            label="Solar Generation"
            value={current ? formatKw(current.solar_kw) : "—"}
            sub={current && current.solar_kw > 0 ? "Generating now" : "No sunlight"}
            icon={<Sun size={22} />}
            tone="amber"
          />
          <Kpi
            label="Battery"
            value={current ? `${current.battery_pct.toFixed(0)}%` : "—"}
            sub={
              current
                ? current.battery_flow_kw >= 0
                  ? `Charging at ${formatKw(current.battery_flow_kw)}`
                  : `Discharging at ${formatKw(Math.abs(current.battery_flow_kw))}`
                : "Waiting for data…"
            }
            icon={<BatteryCharging size={22} />}
            tone="blue"
          />
          <Kpi
            label="Grid Usage"
            value={current ? formatKw(Math.abs(current.grid_kw)) : "—"}
            sub={gridText}
            icon={<Plug size={22} />}
            tone={gridTone}
          />
        </section>

        <section className="charts">
          <div className="card">
            <h3>Consumption — last 24 hours</h3>
            <div className="chart-box">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={historyData}>
                  <defs>
                    <linearGradient id="power" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#159b62" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#159b62" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="solar" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#f5a623" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#f5a623" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e7ece8" />
                  <XAxis dataKey="time" stroke="#7a857e" fontSize={12} interval={3} />
                  <YAxis stroke="#7a857e" fontSize={12} unit=" kW" width={56} />
                  <Tooltip />
                  <Area
                    type="monotone"
                    dataKey="power"
                    name="Consumption (kW)"
                    stroke="#159b62"
                    strokeWidth={2}
                    fill="url(#power)"
                  />
                  <Area
                    type="monotone"
                    dataKey="solar"
                    name="Solar (kW)"
                    stroke="#f5a623"
                    strokeWidth={2}
                    fill="url(#solar)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card">
            <h3>AI Forecast — next 24 hours</h3>
            <div className="chart-box">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={forecastData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e7ece8" />
                  <XAxis dataKey="time" stroke="#7a857e" fontSize={12} interval={3} />
                  <YAxis stroke="#7a857e" fontSize={12} unit=" kW" width={56} />
                  <Tooltip />
                  <Line
                    type="monotone"
                    dataKey="forecast"
                    name="Forecast (kW)"
                    stroke="#3b82f6"
                    strokeWidth={2}
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </section>
        <section className="mid-grid">
          <div className="card stabilizer-card">
            <div className="card-head">
              <h3>
                <Shield size={18} /> Voltage Stabilizer
              </h3>
              {current !== null && (
                <span className={`stab-badge ${stabStatusClass}`}>
                  {current.stabilizer_status}
                </span>
              )}
            </div>
            <div className="stab-stats">
              <div className="stab-stat">
                <span>Voltage</span>
                <b>{current ? current.voltage_v.toFixed(1) : "—"} V</b>
              </div>
              <div className="stab-stat">
                <span>Current</span>
                <b>{current ? current.current_a.toFixed(2) : "—"} A</b>
              </div>
              <div className="stab-stat">
                <span>Frequency</span>
                <b>{current ? current.frequency_hz.toFixed(2) : "—"} Hz</b>
              </div>
              <div className="stab-stat">
                <span>Load</span>
                <b>{current ? current.load_pct.toFixed(1) : "—"} %</b>
              </div>
            </div>
            {current !== null && (
              <div className="stab-load-bar">
                <div
                  className={`stab-load-fill ${stabStatusClass}`}
                  style={{ width: `${Math.min(100, current.load_pct)}%` }}
                />
              </div>
            )}
            <div className="stab-chart">
              <ResponsiveContainer width="100%" height={120}>
                <LineChart data={stabData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e7ece8" />
                  <XAxis dataKey="time" hide />
                  <YAxis
                    stroke="#7a857e"
                    fontSize={11}
                    width={52}
                    domain={[180, 250]}
                  />
                  <Tooltip />
                  <Line
                    type="monotone"
                    dataKey="voltage"
                    name="Voltage (V)"
                    stroke="#7c3aed"
                    strokeWidth={2}
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
              <small>Stabilized voltage — last 24h</small>
            </div>
          </div>

          <div className="card appliances-card">
            <div className="card-head">
              <h3>
                <Power size={18} /> Home Appliances
              </h3>
              <div
                className="auto-switch"
                title={isGuest ? "Guest mode" : "Appliances follow load"}
              >
                <button
                  className={`switch ${autoMode.enabled ? "on" : ""}`}
                  disabled={isGuest}
                  onClick={() => void handleAuto(!autoMode.enabled)}
                  role="switch"
                  aria-checked={autoMode.enabled}
                >
                  <span />
                </button>
                <span className="auto-label">Auto</span>
              </div>
            </div>
            <div className="appliance-list">
              {appliances.map((app) => {
                const busy = toggling === app.id;
                return (
                  <div
                    key={app.id}
                    className={`appliance-row ${app.on ? "on" : "off"}`}
                  >
                    <span className="app-icon">{applianceIcon(app.id)}</span>
                    <div className="app-meta">
                      <b>
                        {app.name}
                        {app.essential && (
                          <em className="essential-tag">essential</em>
                        )}
                      </b>
                      <small>{app.power_kw.toFixed(2)} kW</small>
                    </div>
                    <div className="app-toggle">
                      <span className="app-state">{app.on ? "ON" : "OFF"}</span>
                      <button
                        className={`switch ${app.on ? "on" : ""} ${busy ? "busy" : ""}`}
                        disabled={isGuest || busy}
                        onClick={() => void handleToggle(app)}
                        role="switch"
                        aria-checked={app.on}
                        title={isGuest ? "Guest mode is read-only" : "Toggle appliance"}
                      >
                        <span />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
            <small className="appliance-note">
              {isGuest
                ? "Guest mode — sign in to switch appliances and watch the load react."
                : "Flip a switch to change load instantly — auto mode protects the home above 5.4 kW."}
            </small>
          </div>
        </section>
        <section className="recommend-section">
          <div className="card recommendations">
            <h3>
              <Sparkles size={18} /> AI Optimisation Recommendations
            </h3>
            {optimize !== null && optimize.peak_hour !== null && (
              <p className="peak-summary">
                Next forecast peak: <b>{String(optimize.peak_hour).padStart(2, "0")}:00</b>{" "}
                at ~{optimize.peak_expected_kw?.toFixed(1)} kW
              </p>
            )}
            {optimize === null || optimize.recommendations.length === 0 ? (
              <p className="empty">No recommendations available yet.</p>
            ) : (
              optimize.recommendations.map((rec, index) => (
                <div key={`${rec.title}-${index}`} className="rec-item">
                  <span className={`rec-icon priority-${rec.priority}`}>
                    {recIcon(rec.type)}
                  </span>
                  <div>
                    <b>{rec.title}</b>
                    <span>{rec.message}</span>
                    {rec.estimated_savings_kwh !== null && (
                      <small>
                        Estimated saving: {rec.estimated_savings_kwh?.toFixed(1)} kWh
                      </small>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="card about">
            <h3>Live System</h3>
            <ul>
              <li>
                <Activity size={16} /> Polling backend every 5 seconds
              </li>
              <li>
                <Zap size={16} /> Smart-meter + stabilizer simulator
              </li>
              <li>
                <Sparkles size={16} /> Forecast: scikit-learn RandomForest
              </li>
              <li>
                <Shield size={16} /> Stabilizer read via /api/stabilizer
              </li>
            </ul>
          </div>
        </section>
      </main>

      <footer>
        SmartHome AI Energy Grid Optimizer — {isGuest ? "guest preview" : "demo user"} ·
        backend at http://localhost:8000
      </footer>
    </div>
  );
}

function recIcon(type: Recommendation["type"]) {
  switch (type) {
    case "battery":
      return <BatteryCharging size={18} />;
    case "solar":
      return <Sun size={18} />;
    case "peak":
      return <AlertTriangle size={18} />;
    default:
      return <Sparkles size={18} />;
  }
}