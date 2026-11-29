import { API_URL } from "../api";

/**
 * Typed client for the capstone AI-energy surface of the FastAPI backend.
 * Every dashboard number comes from these endpoints - nothing is faked.
 */

export interface GridState {
  timestamp: string;
  demand_level: "LOW_DEMAND" | "NORMAL" | "HIGH_DEMAND" | "CRITICAL";
  grid_load: number;
  electricity_price: number;
  carbon_intensity: number;
  status: string;
}

export interface Summary {
  home_id: string;
  generated_at: string;
  today_kwh: number;
  today_cost: number;
  peak_load_kw: number;
  predicted_tomorrow_kwh: number;
  forecast_confidence: number;
  potential_savings_kwh: number;
  potential_savings_money: number;
  bill_month_estimate: number;
  month_kwh: number;
  monthly_budget: number | null;
  budget_used_pct: number | null;
  projected_month_cost: number;
  projected_over_budget: number | null;
  days_elapsed: number;
  days_in_month: number;
  appliance_count: number;
  active_appliances: number;
  grid: GridState;
  tariff: number;
}

export interface LiveStatus {
  meter: {
    running: boolean;
    tick_seconds: number;
    ticks: number;
    readings_written: number;
    kwh_written: number;
    last_tick: string | null;
    started_at: string | null;
    last_error: string | null;
  };
  switches: {
    total_kw: number;
    total_a: number;
    voltage_v: number;
    status: string;
    on_count: number;
  };
  latest_reading: {
    timestamp: string;
    appliance_id: string;
    power_w: number;
    energy_kwh: number;
  } | null;
}

export interface HourlyPoint {
  timestamp: string;
  kwh: number;
}

export interface DailyPoint {
  date: string;
  total_kwh: number;
  estimated_cost: number;
  peak_kwh: number;
  peak_hour: number;
}

export interface BreakdownPoint {
  appliance_id: string;
  name: string;
  category: string;
  kwh: number;
  share_pct: number;
}

export interface PeakAnalysis {
  peak_hour: number | null;
  peak_kwh: number;
  avg_kwh: number;
  min_kwh: number;
  profile: { hour: number; kwh: number }[];
  contributions: { appliance_id: string; name: string; kwh: number; share_pct: number }[];
}

export interface ForecastPointAI {
  timestamp: string;
  predicted_kwh: number;
}

export interface ForecastFeature {
  feature: string;
  importance: number;
}

export interface ForecastExplanation {
  model: string;
  top_features: ForecastFeature[];
  avg_hourly_kwh: number;
  busiest_hour: number;
  busiest_hour_avg_kwh: number;
  horizon_hours: number;
  n_training_points: number;
  summary: string;
}

export interface ForecastResponse {
  home_id: string;
  horizon_hours: number;
  model: string;
  generated_at: string;
  points: ForecastPointAI[];
  metrics: { mae: number | null; rmse: number | null; r2: number | null };
  confidence: number;
  explanation: ForecastExplanation | string;
}

export interface Anomaly {
  id: number;
  appliance_id: string;
  timestamp: string;
  actual_usage: number;
  expected_usage: number;
  anomaly_score: number;
  severity: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  method: string;
  description: string;
}

export interface RecommendationRow {
  id: number;
  title: string;
  description: string;
  category: string;
  estimated_saving_kwh: number;
  estimated_saving_money: number;
  priority: string;
  recommended_time: string | null;
}

export interface AlertRow {
  id: number;
  home_id: string | null;
  severity: string;
  title: string;
  message: string;
  source: string;
  created_at: string;
}

export interface ApplianceRow {
  appliance_id: string;
  home_id: string;
  name: string;
  category: string;
  rated_power_w: number;
  status: string;
  live_on?: boolean;
  today_kwh: number;
  week_kwh: number;
  month_kwh: number;
  today_cost: number;
}

export interface ControlAppliance {
  appliance_id: string;
  name: string;
  category: string;
  rated_power_w: number;
  on: boolean;
  watts: number;
  power_factor: number;
  current_a: number;
}

export interface ControlSample {
  timestamp: string;
  ts: string;
  voltage_v: number;
  total_kw: number;
  total_a: number;
}

export interface ControlSnapshot {
  appliances: ControlAppliance[];
  totals: {
    total_kw: number;
    total_a: number;
    voltage_v: number;
    status: string;
    on_count: number;
  };
  history: ControlSample[];
}


export interface AssistantCard {
  label: string;
  value: string;
  hint?: string;
}

export interface AssistantReply {
  intent: string;
  reply: string;
  cards: AssistantCard[];
  suggestions: string[];
}

async function get<T>(path: string): Promise<T> {
  const r = await fetch(`${API_URL}/api/capstone${path}`);
  if (!r.ok) throw new Error(`Backend replied ${r.status} for ${path}`);
  return (await r.json()) as T;
}

async function post<T>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(`${API_URL}/api/capstone${path}`, {
    method: "POST",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    const detail = await r.text().catch(() => "");
    throw new Error(detail || `Backend replied ${r.status} for ${path}`);
  }
  return (await r.json()) as T;
}

export const capApi = {
  summary: () => get<Summary>("/energy/summary"),
  hourly: (hours = 24) =>
    get<{ hours: number; series: HourlyPoint[] }>(`/energy/hourly?hours=${hours}`),
  daily: (days = 30) =>
    get<{ days: number; series: DailyPoint[] }>(`/energy/daily?days=${days}`),
  appliance: (days = 7) =>
    get<{ days: number; breakdown: BreakdownPoint[] }>(`/energy/appliance?days=${days}`),
  peak: (days = 7) => get<PeakAnalysis>(`/energy/peak?days=${days}`),
  appliances: () => get<{ appliances: ApplianceRow[] }>("/appliances"),
  control: () => get<ControlSnapshot>("/control"),
  controlToggle: (id: string) =>
    post<ControlSnapshot>("/control/toggle", { appliance_id: id }),
  controlReset: () => post<ControlSnapshot>("/control/reset"),
  live: () => get<LiveStatus>("/live"),
  liveTick: () =>
    post<{ readings_written: number; kwh_added: number; appliances: string[] }>(
      "/live/tick",
    ),
  liveStart: () => post<{ meter: LiveStatus["meter"] }>("/live/start"),
  liveStop: () => post<{ meter: LiveStatus["meter"] }>("/live/stop"),
  forecast: (horizon: number) => get<ForecastResponse>(`/forecast?horizon=${horizon}`),
  runForecast: (horizon: number) =>
    post<ForecastResponse>(`/forecast/run?horizon=${horizon}`),
  anomalies: () => get<{ count: number; anomalies: Anomaly[] }>("/anomalies"),
  detectAnomalies: () =>
    post<{ total_anomalies: number; severity_counts: Record<string, number> }>(
      "/anomalies/detect",
    ),
  recommendations: () =>
    get<{ count: number; recommendations: RecommendationRow[] }>("/recommendations"),
  generateRecommendations: () =>
    post<{ count: number }>("/recommendations/generate"),
  grid: () => get<{ current: GridState; history: GridState[] }>("/grid"),
  simulateGrid: (level: string) =>
    post<{ current: GridState }>("/grid/simulate", { level }),
  alerts: () => get<{ count: number; alerts: AlertRow[] }>("/alerts"),
  simulate: (mode: "meter" | "hours24" | "days7" | "days30") =>
    post("/simulation/generate", { mode }),
  createAnomaly: () => post("/simulation/anomaly"),
  seedDemo: () => post("/demo/seed?days=30"),
  exportCsv: (days: number) =>
    get<{ filename: string; csv: string }>(`/energy/export?days=${days}`),
  analytics: (days: number) =>
    get<{
      total_kwh: number;
      estimated_cost: number;
      daily: { date: string; kwh: number }[];
      weekly: { week: string; kwh: number }[];
      appliance_breakdown: BreakdownPoint[];
    }>(`/analytics/summary?days=${days}`),
  adminOverview: () =>
    get<{
      collections: Record<string, number>;
      forecast_runs: number;
      anomaly_count: number;
      latest_grid: GridState;
      recent_alerts: AlertRow[];
      checked_at: string;
    }>("/admin/overview"),
  adminUsers: () =>
    get<{
      count: number;
      users: {
        uid: string; name: string; email: string;
        role: string; home_id: string | null; created_at: string;
      }[];
    }>("/admin/users"),
  adminHomes: () =>
    get<{
      count: number;
      homes: {
        home_id: string; owner_id: string | null; location: string;
        electricity_provider: string; tariff_per_kwh: number;
        monthly_budget: number | null; appliance_count: number;
        reading_count: number;
      }[];
    }>("/admin/homes"),
  assistant: (message: string) =>
    post<AssistantReply>("/assistant", { message }),
};

