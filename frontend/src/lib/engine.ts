// In-browser demo engine: a direct TypeScript port of backend/app/{main,rules,kpis}.py.
// Used for the hosted (Vercel) demo so every viewer gets a working, self-contained copy with no server.
// All data is synthetic and lives only in this browser (localStorage). Nothing is sent anywhere.
const DAY = 86400000, HOUR = 3600000;
const KEY = "vittiyaspandan-demo-v2";

type Ev = { event_id: string; account: string; bc_id: string; channel: string; txn_type: string; response_code: string; created_at: number };
type Tk = { id: string; account: string; area: string; bc_id: string; cause: string; action: string; status: string; created_at: number;
  sla_deadline_at: number; resolved_at: number | null; verification_event_id: string | null; episode_type: string; owner_type: string;
  rule_id: string; rule_reason: string; regulatory_track: string; first_failure_at: number; failed_attempts: number; synthetic_history: boolean };
type Acc = { token: string; area: string; state: string };
type State = { areas: { code: string; name: string; kind: string }[]; bcs: { id: string; area: string; cash: number }[]; accounts: Acc[];
  events: Ev[]; tickets: Tk[]; audit: { action: string; hash: string; prev: string }[]; seq: number };

export const RULES = [
  { id: "R1", name: "Repeated withdrawal failure", status: "evaluated", condition: ">= 3 failed AePS / micro-ATM withdrawal attempts by one account within 14 days", owner: "BC first; bank branch if unresolved", sla_days: 2, track: "FIELD_SUPPORT" },
  { id: "R2", name: "DBT credit exception", status: "evaluated", condition: "APBS / DBT credit returned or failed; escalates if unresolved > 7 days", owner: "Bank branch (seeding, mapper, account status)", sla_days: 7, track: "RBI_TAT_REVIEW" },
  { id: "R3", name: "Wage payment rejected", status: "evaluated", condition: "MGNREGA wage transaction rejected or pending; escalates if unresolved > 7 days", owner: "Authorised scheme payment official (block)", sla_days: 7, track: "SCHEME_RECORD" },
  { id: "R4", name: "Long inactivity", status: "catalogue only in v2", condition: "No customer-initiated activity for 180 days", owner: "BC outreach (consent-based)", sla_days: 14, track: "FIELD_SUPPORT" },
];
const RULE = Object.fromEntries(RULES.map(r => [r.id, r]));
const SCEN: Record<string, { rule: string; episode_type: string; owner_type: string; channel: string; txn_type: string; fail_code: string; attempts: number; success_channel: string; success_txn_type: string; action: string }> = {
  biometric_cluster: { rule: "R1", episode_type: "WITHDRAWAL", owner_type: "BC", channel: "AEPS", txn_type: "CASH_WITHDRAWAL", fail_code: "DEMO_BIO_FAIL", attempts: 3, success_channel: "AEPS", success_txn_type: "CASH_WITHDRAWAL", action: "BC to retry with an alternate authentication modality offered by the bank; if it fails again, refer to the branch for biometric / KYC update." },
  bc_cash_out: { rule: "R1", episode_type: "WITHDRAWAL", owner_type: "BC", channel: "AEPS", txn_type: "CASH_WITHDRAWAL", fail_code: "DEMO_CASH_UNAVAILABLE", attempts: 3, success_channel: "AEPS", success_txn_type: "CASH_WITHDRAWAL", action: "BC or corporate BC to restore cash float; customer informed of the next available slot." },
  apbs_desync: { rule: "R2", episode_type: "DBT_CREDIT", owner_type: "BANK_BRANCH", channel: "APBS", txn_type: "APBS_DBT", fail_code: "DEMO_APBS_RETURN", attempts: 1, success_channel: "APBS", success_txn_type: "APBS_DBT", action: "Branch to check Aadhaar seeding, NPCI mapper and account status; customer told the reason. Statutory complaint routes stay open." },
  fto_rejected: { rule: "R3", episode_type: "WAGE_PAYMENT", owner_type: "SCHEME_OFFICIAL", channel: "APBS", txn_type: "WAGE_CREDIT", fail_code: "DEMO_FTO_REJECTED", attempts: 1, success_channel: "APBS", success_txn_type: "WAGE_CREDIT", action: "Scheme payment official to correct the beneficiary record and regenerate the payment; worker told the reason." },
};
const EVIDENCE: Record<string, [string[], string[]]> = { WITHDRAWAL: [["AEPS", "MICRO_ATM"], ["CASH_WITHDRAWAL"]], DBT_CREDIT: [["APBS"], ["APBS_DBT", "DBT_CREDIT"]], WAGE_PAYMENT: [["APBS"], ["WAGE_CREDIT"]] };
const FAIL = Object.fromEntries(Object.entries(SCEN).map(([k, s]) => [s.fail_code, k]));
const AREAS = [["DEMO_1", "Khorabar", "Pilot block"], ["DEMO_2", "Piprauli", "Pilot block"], ["DEMO_3", "Comparison area A", "Comparison"], ["DEMO_4", "Comparison area B", "Comparison"]];
const HISTORY: [number, number, string, number, number | null][] = [
  [0, 25, "biometric_cluster", 20, 2], [0, 26, "apbs_desync", 18, 6], [0, 27, "fto_rejected", 16, 12], [0, 28, "bc_cash_out", 12, 1], [0, 29, "fto_rejected", 9, null], [0, 24, "biometric_cluster", 6, null],
  [1, 25, "biometric_cluster", 21, 1], [1, 26, "apbs_desync", 19, 3], [1, 27, "fto_rejected", 17, 8], [1, 28, "bc_cash_out", 14, 2], [1, 29, "biometric_cluster", 10, 4], [1, 24, "apbs_desync", 5, null],
  [2, 25, "biometric_cluster", 15, 3], [2, 26, "fto_rejected", 13, 10], [2, 27, "bc_cash_out", 8, null],
  [3, 25, "apbs_desync", 16, 2], [3, 26, "biometric_cluster", 11, 5], [3, 27, "fto_rejected", 7, null],
];

// Deterministic 64-hex pseudonymous token / chain hash (FNV-1a based; demo only, not cryptographic).
function hex(input: string) {
  let out = "";
  for (let r = 0; r < 8; r++) { let h = 0x811c9dc5 ^ r; for (let i = 0; i < input.length; i++) { h ^= input.charCodeAt(i); h = Math.imul(h, 0x01000193); } out += (h >>> 0).toString(16).padStart(8, "0"); }
  return out;
}
const iso = (t: number | null) => (t === null ? null : new Date(t).toISOString().slice(0, -1));
const fmtDay = (t: number) => new Date(t).toLocaleDateString("en-GB", { day: "2-digit", month: "short", timeZone: "UTC" });
class HttpError extends Error { }

function uid(s: State) { s.seq += 1; return `${Date.now().toString(16)}-${s.seq.toString(16).padStart(6, "0")}-${hex(String(Math.random())).slice(0, 12)}`; }
function audit(s: State, action: string, payload: unknown) {
  const prev = s.audit.length ? s.audit[s.audit.length - 1].hash : "GENESIS";
  s.audit.push({ action, prev, hash: hex(prev + action + JSON.stringify(payload)) });
}

function inject(s: State, acc: Acc, bc: string, scenario: string, first: number) {
  const sp = SCEN[scenario];
  for (let k = 0; k < sp.attempts; k++) s.events.push({ event_id: uid(s), account: acc.token, bc_id: bc, channel: sp.channel, txn_type: sp.txn_type, response_code: sp.fail_code, created_at: first + 3 * HOUR * k });
}

function evaluate(s: State, acc: Acc, bc: string, at: number, synthetic = false): Tk | null {
  if (s.tickets.some(t => t.account === acc.token && t.status === "OPEN")) return null;
  let recent = s.events.filter(e => e.account === acc.token && e.response_code !== "00" && e.created_at >= at - 14 * DAY && e.created_at <= at).sort((a, b) => a.created_at - b.created_at);
  const closed = s.tickets.filter(t => t.account === acc.token && t.status === "RESOLVED_VERIFIED").sort((a, b) => (b.resolved_at ?? 0) - (a.resolved_at ?? 0))[0];
  if (closed) recent = recent.filter(e => e.created_at > (closed.resolved_at ?? 0));
  const groups = new Map<string, Ev[]>();
  for (const e of recent) { const k = FAIL[e.response_code]; if (k) { if (!groups.has(k)) groups.set(k, []); groups.get(k)!.push(e); } }
  for (const [key, evs] of groups) {
    const sp = SCEN[key], rule = RULE[sp.rule];
    if (evs.length < (rule.id === "R1" ? 3 : 1)) continue;
    const first = evs[0].created_at;
    const what = ({ WITHDRAWAL: "AePS withdrawal attempts", DBT_CREDIT: "DBT credit via APBS", WAGE_PAYMENT: "MGNREGA wage credit" } as Record<string, string>)[sp.episode_type];
    const t: Tk = { id: uid(s), account: acc.token, area: acc.area, bc_id: bc, cause: key, action: sp.action, status: "OPEN", created_at: at,
      sla_deadline_at: first + rule.sla_days * DAY, resolved_at: null, verification_event_id: null, episode_type: sp.episode_type, owner_type: sp.owner_type,
      rule_id: rule.id, rule_reason: `${rule.id} · ${evs.length} failed ${what} since ${fmtDay(first)}. Rule: ${rule.condition}.`, regulatory_track: rule.track,
      first_failure_at: first, failed_attempts: evs.length, synthetic_history: synthetic };
    s.tickets.push(t); acc.state = "FRICTION_STRANDED";
    return t;
  }
  return null;
}

function success(s: State, t: Tk, at?: number): Ev {
  const sp = SCEN[t.cause];
  const e = { event_id: uid(s), account: t.account, bc_id: t.bc_id, channel: sp.success_channel, txn_type: sp.success_txn_type, response_code: "00", created_at: at ?? Date.now() };
  s.events.push(e); return e;
}
function close(s: State, t: Tk, e: Ev) {
  t.status = "RESOLVED_VERIFIED"; t.verification_event_id = e.event_id; t.resolved_at = e.created_at;
  const a = s.accounts.find(x => x.token === t.account); if (a) a.state = "PRE_DORMANT_RISK";
}
function matches(t: Tk, e: Ev | undefined) {
  if (!e || e.account !== t.account || e.response_code !== "00" || e.created_at <= t.created_at) return false;
  const [ch, ty] = EVIDENCE[t.episode_type]; return ch.includes(e.channel) && ty.includes(e.txn_type);
}

function seed(): State {
  const now = Date.now();
  const s: State = { areas: [], bcs: [], accounts: [], events: [], tickets: [], audit: [], seq: 0 };
  AREAS.forEach(([code, name, kind], i) => {
    s.areas.push({ code, name, kind }); s.bcs.push({ id: `BC_${i + 1}`, area: code, cash: 15000 + i * 5000 });
    for (let j = 0; j < 30; j++) s.accounts.push({ token: hex(`synthetic:${i}:${j}`), area: code, state: j > 20 ? "PRE_DORMANT_RISK" : "TRULY_ACTIVE" });
  });
  for (const [ai, aj, scen, ago, restore] of HISTORY) {
    const acc = s.accounts.find(a => a.token === hex(`synthetic:${ai}:${aj}`))!; const bc = `BC_${ai + 1}`; const first = now - ago * DAY;
    inject(s, acc, bc, scen, first);
    const t = evaluate(s, acc, bc, first + 12 * HOUR, true);
    if (t && restore !== null) close(s, t, success(s, t, first + restore * DAY));
  }
  audit(s, "SEED", { synthetic_accounts: 120, synthetic_history: true });
  return s;
}

function load(): State {
  try { const raw = localStorage.getItem(KEY); if (raw) return JSON.parse(raw) as State; } catch { /* fall through to a fresh seed */ }
  const s = seed(); save(s); return s;
}
function save(s: State) { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch { /* storage full or blocked: demo still works in memory */ } }
export function resetDemo() { const s = seed(); save(s); }

function km(d: [number, boolean][]) {
  const pts = [...d].sort((a, b) => a[0] - b[0] || Number(a[1]) - Number(b[1]));
  let atRisk = pts.length, surv = 1, median: number | null = null, i = 0;
  const curve = [{ day: 0, still_unresolved: 1 }];
  while (i < pts.length) {
    const t = pts[i][0]; const deaths = pts.filter(p => p[0] === t && p[1]).length; const ties = pts.filter(p => p[0] === t).length;
    if (deaths) { surv *= 1 - deaths / atRisk; curve.push({ day: Math.round(t * 100) / 100, still_unresolved: Math.round(surv * 1e4) / 1e4 }); if (median === null && surv <= 0.5) median = Math.round(t * 10) / 10; }
    atRisk -= ties; i += ties;
  }
  return { curve, median };
}
const days = (a: number, b: number) => Math.max((b - a) / DAY, 0);
function summarise(g: Tk[], now: number) {
  const dur: [number, boolean][] = []; let breaches = 0; const att: number[] = [];
  for (const t of g) { const end = t.status === "RESOLVED_VERIFIED" ? t.resolved_at! : now; dur.push([days(t.first_failure_at, end), t.status === "RESOLVED_VERIFIED"]); if (end > t.sla_deadline_at) breaches++; att.push(t.failed_attempts); }
  const { curve, median } = dur.length ? km(dur) : { curve: [], median: null };
  return { episodes: g.length, open: g.filter(t => t.status === "OPEN").length, verified_restored: g.filter(t => t.status === "RESOLVED_VERIFIED").length,
    median_restoration_days: median, sla_breaches: breaches, open_past_sla: g.filter(t => t.status === "OPEN" && now > t.sla_deadline_at).length,
    avg_failed_attempts: att.length ? Math.round((att.reduce((a, b) => a + b, 0) / att.length) * 10) / 10 : null, curve };
}

function view(s: State) {
  const now = Date.now();
  return {
    mode: "synthetic",
    areas: s.areas.map(a => { const acc = s.accounts.filter(x => x.area === a.code); const stranded = acc.filter(x => x.state === "FRICTION_STRANDED").length;
      return { code: a.code, name: a.name, kind: a.kind, accounts: acc.length, stranded, open_episodes: s.tickets.filter(t => t.area === a.code && t.status === "OPEN").length, service_score: Math.round(1000 * (1 - stranded / Math.max(acc.length, 1))) / 10 }; }),
    tickets: [...s.tickets].sort((a, b) => b.created_at - a.created_at).map(t => ({ id: t.id, area: t.area, token: t.account.slice(0, 12), cause: t.cause, action: t.action, status: t.status, bc_id: t.bc_id,
      created_at: iso(t.created_at), sla_deadline_at: iso(t.sla_deadline_at), verification_event_id: t.verification_event_id, episode_type: t.episode_type, owner_type: t.owner_type,
      rule_id: t.rule_id, rule_reason: t.rule_reason, regulatory_track: t.regulatory_track, first_failure_at: iso(t.first_failure_at), failed_attempts: t.failed_attempts,
      resolved_at: iso(t.resolved_at), sla_breached: (t.resolved_at ?? now) > t.sla_deadline_at, escalation: (t.resolved_at ?? now) > t.sla_deadline_at && t.status === "OPEN" ? "LDM review list" : null, synthetic_history: t.synthetic_history })),
    bc: s.bcs.map(b => ({ id: b.id, cash: b.cash, area: b.area })),
  };
}
function kpis(s: State) {
  const now = Date.now(); const t = s.tickets;
  return { mode: "synthetic", definition: "Restoration time: first failure to verified successful service of the same type. Kaplan-Meier median; open episodes censored at now.",
    overall: summarise(t, now),
    by_episode: Object.fromEntries(["WITHDRAWAL", "DBT_CREDIT", "WAGE_PAYMENT"].map(e => [e, summarise(t.filter(x => x.episode_type === e), now)])),
    by_owner: Object.fromEntries(["BC", "BANK_BRANCH", "SCHEME_OFFICIAL"].map(o => [o, summarise(t.filter(x => x.owner_type === o), now)])),
    escalations: t.filter(x => x.status === "OPEN" && now > x.sla_deadline_at).map(x => ({ id: x.id, area: x.area, owner: x.owner_type, episode: x.episode_type, days_open: Math.round(days(x.first_failure_at, now) * 10) / 10 })) };
}

export function handle(path: string, body?: unknown): unknown {
  const s = load();
  const done = <T,>(r: T) => { save(s); return r; };
  if (path === "/api/v1/pilot") return view(s);
  if (path === "/api/v1/kpis") return kpis(s);
  if (path === "/api/v1/rules") return { tier: 1, rules: RULES };
  if (path === "/api/v1/audit/verify") { let prev = "GENESIS"; for (const r of s.audit) { if (r.prev !== prev) return { valid: false }; prev = r.hash; } return { valid: true, entries: s.audit.length }; }
  if (path === "/api/v1/simulator/trigger") {
    const b = body as { lgd_panchayat_code: string; scenario_type: string };
    if (!SCEN[b.scenario_type]) throw new HttpError("Unknown scenario");
    const acc = s.accounts.filter(a => a.area === b.lgd_panchayat_code).slice(0, 5);
    if (!acc.length) throw new HttpError("Unknown area");
    const bc = s.bcs.find(x => x.area === b.lgd_panchayat_code)!.id; const now = Date.now(); let created = 0, noFlag = 0;
    acc.forEach((a, idx) => { if (s.tickets.some(t => t.account === a.token && t.status === "OPEN")) return; inject(s, a, bc, b.scenario_type, now - (idx + 1) * DAY); if (evaluate(s, a, bc, now)) created++; else noFlag++; });
    audit(s, "SIMULATION", b); return done({ tickets_created: created, events_without_flag: noFlag });
  }
  let m = path.match(/^\/api\/v1\/demo\/(.+)\/success$/);
  if (m) { const t = s.tickets.find(x => x.id === m![1]); if (!t) throw new HttpError("Unknown ticket"); const e = success(s, t); audit(s, "SYNTHETIC_SUCCESS", { event: e.event_id }); return done({ event_id: e.event_id }); }
  m = path.match(/^\/api\/v1\/tickets\/(.+)\/resolve$/);
  if (m) {
    const t = s.tickets.find(x => x.id === m![1]); if (!t) throw new HttpError("Unknown ticket");
    const ev = (body as { verification_event_id: string }).verification_event_id;
    if (t.status === "RESOLVED_VERIFIED") { if (t.verification_event_id === ev) return { success: true }; throw new HttpError("Ticket already verified with different evidence"); }
    const e = s.events.find(x => x.event_id === ev);
    if (!matches(t, e)) throw new HttpError("Matching successful post-intervention evidence required");
    close(s, t, e!); audit(s, "VERIFIED_RESOLUTION", { ticket: t.id, event: ev }); return done({ success: true });
  }
  throw new HttpError("Not found");
}
