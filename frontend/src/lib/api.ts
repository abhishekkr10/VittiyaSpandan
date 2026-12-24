// VittiyaSpandan API Client — Typed fetch wrappers for all backend endpoints

const BASE_URL = "http://localhost:8000";

// ─── Types ───────────────────────────────────────────────────────────────────

export interface PanchayatMetrics {
  lgd_panchayat_code: string;
  panchayat_name: string;
  block_name: string;
  district_name: string;
  latitude: number;
  longitude: number;
  total_pmjdy_accounts: number;
  female_account_ratio: number;
  micro_fi_access: number;
  micro_fi_usage: number;
  micro_fi_quality: number;
  micro_fi_composite: number;
}

export interface AccountCohort {
  engagement_state:
    | "TRULY_ACTIVE"
    | "PASS_THROUGH"
    | "FRICTION_STRANDED"
    | "PRE_DORMANT_RISK"
    | "INOPERATIVE_24M";
  count: number;
  percentage: number;
}

export interface BCNode {
  bc_id: string;
  panchayat_name: string;
  status: "ACTIVE" | "LOW_FLOAT" | "ZOMBIE_OFFLINE";
  current_cash_float_inr: number;
  predicted_72h_demand_inr: number;
  shortfall: number;
  has_face_rd: boolean;
  has_iris_scanner: boolean;
  uptime_7d_pct: number;
  agent_gender: string;
  is_bank_sakhi: boolean;
}

export interface InterventionTicket {
  ticket_id: string;
  account_token_id: string;
  panchayat_name: string;
  root_cause_code: string;
  recommended_action: string;
  required_modality: string;
  priority_score: number;
  status: "OPEN" | "IN_PROGRESS" | "RESOLVED_VERIFIED" | "SLA_BREACHED";
  sla_deadline_at: string;
  created_at: string;
}

export interface LiquidityForecast {
  bc_id: string;
  panchayat_name: string;
  current_float: number;
  p50_demand: number;
  p90_demand: number;
  shortfall_p90: number;
  alert_level: "NORMAL" | "WARNING" | "CRITICAL";
}

export interface FIIndexResponse {
  district_code: string;
  block_code: string;
  panchayats: PanchayatMetrics[];
  aggregate_fi_access: number;
  aggregate_fi_usage: number;
  aggregate_fi_quality: number;
  aggregate_fi_composite: number;
}

export interface AccountabilityRow {
  bank_name: string;
  total_accounts: number;
  usage_conversion_rate: number;
  sla_resolution_48h_pct: number;
  rank: number;
}

export interface AccountabilityResponse {
  leaderboard: AccountabilityRow[];
}

export interface CohortResponse {
  lgd_panchayat_code: string;
  cohorts: AccountCohort[];
}

export interface ZombieAlertResponse {
  block_code: string;
  zombie_bcs: BCNode[];
}

export interface LiquidityForecastResponse {
  block_code: string;
  dbt_date: string;
  forecasts: LiquidityForecast[];
}

export interface TicketQueueResponse {
  tickets: InterventionTicket[];
  total: number;
}

export interface VoicePreviewResponse {
  ticket_id: string;
  language: string;
  script_text: string;
  audio_url?: string;
}

export interface SimulationRequest {
  scenario_type: string;
  lgd_panchayat_code: string;
  intensity: number;
}

export interface SimulationResponse {
  scenario_id: string;
  events_injected: number;
  tickets_created: number;
  fi_index_updated: boolean;
  message: string;
}

export interface TelemetryEvent {
  event_type: string;
  timestamp: string;
  payload: Record<string, unknown>;
}

// ─── Fetch Helper ────────────────────────────────────────────────────────────

async function apiFetch<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  const url = `${BASE_URL}${path}`;
  const res = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
    ...options,
  });
  if (!res.ok) {
    const errorBody = await res.text().catch(() => "Unknown error");
    throw new Error(`API ${res.status}: ${errorBody}`);
  }
  return res.json() as Promise<T>;
}

// ─── API Functions ───────────────────────────────────────────────────────────

/** Ingest telemetry events */
export async function ingestTelemetry(
  events: TelemetryEvent[]
): Promise<{ ingested: number }> {
  return apiFetch("/api/v1/telemetry/ingest", {
    method: "POST",
    body: JSON.stringify(events),
  });
}

/** Trigger simulation scenario */
export async function triggerSimulation(
  req: SimulationRequest
): Promise<SimulationResponse> {
  return apiFetch("/api/v1/simulation/trigger", {
    method: "POST",
    body: JSON.stringify(req),
  });
}

/** Get Micro FI-Index for district/block */
export async function getFIIndex(
  districtCode: string,
  blockCode?: string
): Promise<FIIndexResponse> {
  const params = new URLSearchParams({ district_code: districtCode });
  if (blockCode) params.set("block_code", blockCode);
  return apiFetch(`/api/v1/governance/fi-index?${params.toString()}`);
}

/** Get Bank SLA accountability leaderboard */
export async function getAccountability(): Promise<AccountabilityResponse> {
  return apiFetch("/api/v1/governance/accountability");
}

/** Get 5-State cohort engagement breakdown */
export async function getCohorts(
  lgdPanchayatCode: string
): Promise<CohortResponse> {
  return apiFetch(
    `/api/v1/analytics/cohorts?lgd_panchayat_code=${encodeURIComponent(lgdPanchayatCode)}`
  );
}

/** Get 72h BC liquidity forecast */
export async function getLiquidityForecast(
  blockCode: string,
  dbtDate?: string
): Promise<LiquidityForecastResponse> {
  const params = new URLSearchParams({ block_code: blockCode });
  if (dbtDate) params.set("dbt_date", dbtDate);
  return apiFetch(`/api/v1/bc/liquidity-forecast?${params.toString()}`);
}

/** Get Zombie BC alerts */
export async function getZombieAlerts(
  blockCode: string
): Promise<ZombieAlertResponse> {
  return apiFetch(
    `/api/v1/bc/zombie-alerts?block_code=${encodeURIComponent(blockCode)}`
  );
}

/** Get field intervention tickets */
export async function getTicketQueue(
  bcId?: string,
  status?: string
): Promise<TicketQueueResponse> {
  const params = new URLSearchParams();
  if (bcId) params.set("bc_id", bcId);
  if (status) params.set("status", status);
  const qs = params.toString();
  return apiFetch(`/api/v1/tickets/queue${qs ? `?${qs}` : ""}`);
}

/** Resolve a ticket */
export async function resolveTicket(
  ticketId: string
): Promise<{ success: boolean; message: string }> {
  return apiFetch(`/api/v1/tickets/${encodeURIComponent(ticketId)}/resolve`, {
    method: "POST",
  });
}

/** Get voice script preview for a ticket */
export async function getVoicePreview(
  ticketId: string,
  language: string = "hi"
): Promise<VoicePreviewResponse> {
  return apiFetch(
    `/api/v1/alerts/voice-preview?ticket_id=${encodeURIComponent(ticketId)}&language=${encodeURIComponent(language)}`
  );
}
