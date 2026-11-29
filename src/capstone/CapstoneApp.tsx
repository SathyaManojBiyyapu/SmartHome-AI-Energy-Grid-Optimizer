import { useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import {
  Activity, BarChart3, Beaker, Bell, BellRing, Brain, Grid3X3, LayoutDashboard,
  Menu, Plug, Power, ServerCog, Waves, X,
} from "lucide-react";
import { capApi } from "./api";
import type { AlertRow } from "./api";
import Dashboard from "./pages/Dashboard";
import Appliances from "./pages/Appliances";
import Control from "./pages/Control";
import Insights from "./pages/Insights";
import History from "./pages/History";
import GridMonitor from "./pages/GridMonitor";
import Simulation from "./pages/Simulation";
import System from "./pages/System";
import Alerts from "./pages/Alerts";
import Assistant from "./Assistant";
import type { LoginResponse } from "../api";

const NAV = [
  { to: "", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "analytics", label: "Energy Analytics", icon: BarChart3 },
  { to: "appliances", label: "Appliances", icon: Plug },
  { to: "control", label: "Live Control", icon: Power },
  { to: "ai", label: "AI Insights", icon: Brain },
  { to: "forecast", label: "Forecast", icon: Waves },
  { to: "grid", label: "Grid Monitor", icon: Grid3X3 },
  { to: "history", label: "History", icon: Activity },
  { to: "alerts", label: "Alerts", icon: BellRing },
  { to: "simulation", label: "Demo Mode", icon: Beaker },
  { to: "system", label: "System", icon: ServerCog },
];

const SEV_CLASS: Record<string, string> = {
  LOW: "sev-low", MEDIUM: "sev-medium",
  HIGH: "sev-high", CRITICAL: "sev-critical",
};

export default function CapstoneApp({
  session,
  onSignOut,
}: {
  session: LoginResponse;
  onSignOut: () => void;
}) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [bellOpen, setBellOpen] = useState(false);
  const [alerts, setAlerts] = useState<AlertRow[]>([]);

  useEffect(() => {
    let alive = true;
    const pull = async () => {
      try {
        const r = await capApi.alerts();
        if (alive) setAlerts(r.alerts);
      } catch {
        /* the header must never break the app */
      }
    };
    void pull();
    const t = setInterval(() => { void pull(); }, 30000);
    return () => { alive = false; clearInterval(t); };
  }, []);

  const urgent = alerts.filter(
    (a) => ["CRITICAL", "HIGH"].includes((a.severity ?? "").toUpperCase()),
  ).length;

  return (
    <div className="csp">
      {/* ---- Top menu bar ---- */}
      <header className="csp-topbar">
        <div className="csp-brand">
          <Brain size={22} />
          <div>
            <b>Smart Home AI</b>
            <span>Energy Grid Analyzer</span>
          </div>
        </div>

        <nav className="csp-menu" aria-label="Main menu">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={label}
              to={to}
              end={end}
              onClick={() => setMenuOpen(false)}
              className={({ isActive }) =>
                `csp-nav${isActive ? " active" : ""}`
              }
            >
              <Icon size={15} />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="csp-topbar-right">
          <div className="csp-bell-wrap">
            <button className="csp-bell" aria-label="Notifications"
                    onClick={() => setBellOpen((o) => !o)}>
              <Bell size={17} />
              {alerts.length > 0 && (
                <span className={`csp-bell-badge${urgent > 0 ? " urgent" : ""}`}>
                  {alerts.length}
                </span>
              )}
            </button>
            {bellOpen && (
              <div className="csp-bell-menu">
                <div className="csp-bell-head">
                  Notifications
                  <span className={`csp-chip${urgent > 0 ? " sev-high" : ""}`}>
                    {urgent} urgent
                  </span>
                </div>
                {alerts.slice(0, 5).map((a) => (
                  <NavLink key={a.id} to="alerts" className="csp-bell-item"
                           onClick={() => setBellOpen(false)}>
                    <span className={`csp-chip ${SEV_CLASS[(a.severity ?? "").toUpperCase()] ?? ""}`}>
                      {a.severity}
                    </span>
                    <strong>{a.title}</strong>
                    <em>{a.created_at.slice(5, 16).replace("T", " ")}</em>
                  </NavLink>
                ))}
                {alerts.length === 0 && (
                  <p className="csp-note">No notifications yet.</p>
                )}
                <NavLink to="alerts" className="csp-bell-foot"
                         onClick={() => setBellOpen(false)}>
                  View all alerts →
                </NavLink>
              </div>
            )}
          </div>
          <span className="csp-home-chip">
            <Bell size={13} /> HOME-001
          </span>
          <span className="csp-user-name">{session.name}</span>
          <button className="csp-signout" onClick={onSignOut}>Sign out</button>
          <button
            className="csp-burger"
            aria-label="Toggle menu"
            onClick={() => setMenuOpen((o) => !o)}
          >
            {menuOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>
      </header>

      {/* ---- Mobile dropdown menu ---- */}
      {menuOpen && (
        <nav className="csp-mobile-menu" aria-label="Mobile menu">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={label}
              to={to}
              end={end}
              onClick={() => setMenuOpen(false)}
              className={({ isActive }) =>
                `csp-nav${isActive ? " active" : ""}`
              }
            >
              <Icon size={16} />
              {label}
            </NavLink>
          ))}
        </nav>
      )}

      <main className="csp-main">
        <Routes>
          <Route index element={<Dashboard />} />
          <Route path="analytics" element={<Dashboard analytics />} />
          <Route path="appliances" element={<Appliances />} />
          <Route path="control" element={<Control />} />
          <Route path="ai" element={<Insights tab="ai" />} />
          <Route path="forecast" element={<Insights tab="forecast" />} />
          <Route path="grid" element={<GridMonitor />} />
          <Route path="history" element={<History />} />
          <Route path="alerts" element={<Alerts />} />
          <Route path="simulation" element={<Simulation />} />
          <Route path="system" element={<System />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>

      <Assistant />
    </div>
  );
}
