/**
 * Typed client for the FastAPI backend of the Smart-Home AI Energy Grid
 * Optimizer. The API base URL comes from VITE_API_URL (see .env) and
 * defaults to http://127.0.0.1:8000 for local development. The launcher binds
 * the backend to IPv4, so using the explicit loopback address also avoids
 * localhost resolving to IPv6 on systems where the backend is not listening
 * on ::1.
 */

export const API_URL: string =
  import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";

export interface CurrentReading {
  timestamp: string;
  power_kw: number;
  solar_kw: number;
  battery_pct: number;
  battery_flow_kw: number; // positive = charging, negative = discharging
  grid_kw: number; // positive = importing, negative = exporting
  peak_warning: boolean;
  peak_message: string | null;
  voltage_v: number;
  current_a: number;
  frequency_hz: number;
  load_pct: number;
  stabilizer_status: string;
}

export interface HistoryPoint {
  timestamp: string;
  power_kw: number;
  solar_kw: number;
  battery_pct: number;
  grid_kw: number;
}

export interface ForecastPoint {
  timestamp: string;
  power_kw: number;
}

export interface Recommendation {
  type: "appliance" | "battery" | "peak" | "solar";
  title: string;
  message: string;
  priority: "high" | "medium" | "low";
  estimated_savings_kwh: number | null;
}

export interface OptimizeResponse {
  generated_at: string;
  peak_hour: number | null;
  peak_expected_kw: number | null;
  recommendations: Recommendation[];
}

export interface StabilizerReading {
  timestamp: string;
  voltage_v: number;
  current_a: number;
  frequency_hz: number;
  load_pct: number;
  status: string;
}

export interface Appliance {
  id: string;
  name: string;
  power_kw: number;
  on: boolean;
  essential: boolean;
}

export interface AutoMode {
  enabled: boolean;
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface LoginResponse {
  name: string;
  role: "user" | "guest";
  token: string;
}

async function get<T>(path: string): Promise<T> {
  const response = await fetch(`${API_URL}${path}`);
  if (!response.ok) {
    throw new Error(`Backend replied ${response.status} for ${path}`);
  }
  return (await response.json()) as T;
}

async function post<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    throw new Error(`Backend replied ${response.status} for ${path}`);
  }
  return (await response.json()) as T;
}

export const api = {
  current: (): Promise<CurrentReading> => get("/api/current"),
  history: (hours = 24): Promise<HistoryPoint[]> =>
    get(`/api/history?hours=${hours}`),
  forecast: (hours = 24): Promise<ForecastPoint[]> =>
    get(`/api/forecast?hours=${hours}`),
  optimize: (): Promise<OptimizeResponse> => get("/api/optimize"),
  stabilizer: (): Promise<StabilizerReading> => get("/api/stabilizer"),
  stabilizerHistory: (hours = 24): Promise<StabilizerReading[]> =>
    get(`/api/stabilizer/history?hours=${hours}`),
  appliances: (): Promise<Appliance[]> => get("/api/appliances"),
  toggleAppliance: (id: string): Promise<Appliance> =>
    post(`/api/appliances/${id}/toggle`),
  autoMode: (): Promise<AutoMode> => get("/api/auto-mode"),
  setAutoMode: (enabled: boolean): Promise<AutoMode> =>
    post("/api/auto-mode", { enabled }),
  login: (req: LoginRequest): Promise<LoginResponse> =>
    post("/api/login", req),
};