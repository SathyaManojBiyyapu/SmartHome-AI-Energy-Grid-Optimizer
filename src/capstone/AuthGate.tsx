import { useState } from "react";
import type { FormEvent } from "react";
import { Activity, Brain, LockKeyhole, ShieldCheck, Sparkles, Zap } from "lucide-react";
import { api } from "../api";
import type { LoginResponse } from "../api";
import CapstoneApp from "./CapstoneApp";

const SESSION_KEY = "smarthome-capstone-session";

function readSession(): LoginResponse | null {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const session: unknown = JSON.parse(raw);
    if (
      typeof session === "object" &&
      session !== null &&
      "name" in session &&
      "role" in session &&
      "token" in session &&
      typeof session.name === "string" &&
      (session.role === "user" || session.role === "guest") &&
      typeof session.token === "string"
    ) {
      return session as LoginResponse;
    }
  } catch {
    localStorage.removeItem(SESSION_KEY);
  }
  return null;
}

export default function AuthGate() {
  const [session, setSession] = useState<LoginResponse | null>(readSession);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const signIn = async (user: string, pass: string) => {
    setBusy(true);
    setError(null);
    try {
      const result = await api.login({ username: user, password: pass });
      localStorage.setItem(SESSION_KEY, JSON.stringify(result));
      setSession(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to sign in.");
    } finally {
      setBusy(false);
    }
  };

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void signIn(username, password);
  };

  const signOut = () => {
    localStorage.removeItem(SESSION_KEY);
    setSession(null);
  };

  if (session) return <CapstoneApp session={session} onSignOut={signOut} />;

  return (
    <div className="csp-login">
      <section className="csp-login-intro">
        <div className="csp-login-brand">
          <Brain size={28} />
          <span>
            <strong>Smart Home AI</strong>
            <small>Energy Grid Analyzer</small>
          </span>
        </div>
        <div className="csp-login-copy">
          <span className="csp-login-eyebrow">SMARTER ENERGY STARTS HERE</span>
          <h1>Power your home with better insights.</h1>
          <p>
            Track live energy use, understand your grid, and let AI help you
            make every watt count.
          </p>
          <ul>
            <li><Activity size={17} /> Live energy monitoring</li>
            <li><ShieldCheck size={17} /> Appliance and grid insights</li>
            <li><Sparkles size={17} /> AI forecasts and recommendations</li>
          </ul>
        </div>
        <span className="csp-login-footnote">Smart Home Energy Optimizer</span>
      </section>

      <section className="csp-login-panel">
        <form className="csp-login-form" onSubmit={submit}>
          <div className="csp-login-mobile-brand">
            <Zap size={24} /> Smart Home AI
          </div>
          <span className="csp-login-eyebrow">WELCOME BACK</span>
          <h2>Sign in to your home</h2>
          <p className="csp-login-subtitle">
            Enter your account details to open your energy dashboard.
          </p>

          <label htmlFor="csp-username">Email or username</label>
          <input
            id="csp-username"
            autoComplete="username"
            autoFocus
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            placeholder="user@demo.com"
            required
          />

          <label htmlFor="csp-password">Password</label>
          <input
            id="csp-password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            placeholder="Enter your password"
            required
          />

          {error && <p className="csp-login-error" role="alert">{error}</p>}

          <button className="csp-login-submit" type="submit" disabled={busy}>
            <LockKeyhole size={17} />
            {busy ? "Signing in..." : "Sign in"}
          </button>
          <div className="csp-login-separator"><span>or</span></div>
          <button
            className="csp-login-guest"
            type="button"
            disabled={busy}
            onClick={() => void signIn("guest", "guest")}
          >
            Continue as guest
          </button>
          <p className="csp-login-demo">
            Demo account: <b>user@demo.com</b> / <b>demo123</b>
          </p>
        </form>
      </section>
    </div>
  );
}
