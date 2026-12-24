"""VittiyaSpandan prototype v2. Synthetic pilot only.

No live bank, NPCI, PFMS or NREGASoft integration and no production authentication.
v2 adds: explainable Tier-1 rules over the event stream, service episodes, owner
routing (BC / bank branch / scheme official), regulatory-track tagging, and
restoration-time KPIs (Kaplan-Meier median with censoring, SLA breaches, repeat attempts).
"""
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from uuid import uuid4
import hashlib, json
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from app.database import Base, engine, get_db, SessionLocal
from app.models import GeoPanchayat, BCNode, AccountToken, TelemetryEvent, InterventionTicket, AuditLedger
from app import rules
from app.kpis import compute_kpis


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)  # stored naive-UTC (SQLite)


def audit(db, action, payload):
    previous = db.query(AuditLedger).order_by(AuditLedger.log_id.desc()).first()
    prev = previous.payload_hash if previous else "GENESIS"
    digest = hashlib.sha256((prev + action + json.dumps(payload, sort_keys=True, default=str)).encode()).hexdigest()
    db.add(AuditLedger(actor_id="synthetic-demo", action_type=action, payload_hash=digest, prev_log_hash=prev))
    db.flush()


# Pilot blocks from the proposal (Khorabar, Piprauli) plus two comparison areas.
# All accounts, events and outcomes are SYNTHETIC; names indicate the proposed geography only.
AREAS = [("DEMO_1", "Khorabar", "Pilot block"), ("DEMO_2", "Piprauli", "Pilot block"),
         ("DEMO_3", "Comparison area A", "Comparison"), ("DEMO_4", "Comparison area B", "Comparison")]


SEED_HISTORY = True  # tests switch this off to check the v1 contract on a clean seed


def seed(db, with_history=None):
    if with_history is None:
        with_history = SEED_HISTORY
    if db.query(GeoPanchayat).count():
        return
    now = utcnow()
    for i, (code, name, kind) in enumerate(AREAS):
        db.add(GeoPanchayat(lgd_panchayat_code=code, panchayat_name=name, block_name=kind, district_name="Gorakhpur",
                            latitude=26.7 + i * .02, longitude=83.2 + i * .03, total_pmjdy_accounts=30, female_account_ratio=.5))
        db.add(BCNode(bc_id=f"BC_{i+1}", lgd_panchayat_code=code, sponsor_bank_iin="DEMO", corporate_bc_name="Pilot network",
                      latitude=26.7, longitude=83.2, current_cash_float_inr=15000 + i * 5000, uptime_7d_pct=95, has_face_rd=False))
        for j in range(30):
            db.add(AccountToken(account_token_id=hashlib.sha256(f"synthetic:{i}:{j}".encode()).hexdigest(), lgd_panchayat_code=code,
                                issuer_bank_iin="DEMO", gender_cohort="F" if j % 2 else "M",
                                last_customer_txn_at=now - timedelta(days=j * 4),
                                engagement_state="PRE_DORMANT_RISK" if j > 20 else "TRULY_ACTIVE"))
    db.flush()
    if with_history:
        seed_history(db, now)
    audit(db, "SEED", {"synthetic_accounts": 120, "synthetic_history": with_history})
    db.commit()


# Deterministic synthetic history so the restoration KPIs are demonstrable on first load.
# (area index, account index, scenario, days since first failure, days to restore or None=still open)
HISTORY = [
    (0, 25, "biometric_cluster", 20, 2), (0, 26, "apbs_desync", 18, 6), (0, 27, "fto_rejected", 16, 12),
    (0, 28, "bc_cash_out", 12, 1), (0, 29, "fto_rejected", 9, None), (0, 24, "biometric_cluster", 6, None),
    (1, 25, "biometric_cluster", 21, 1), (1, 26, "apbs_desync", 19, 3), (1, 27, "fto_rejected", 17, 8),
    (1, 28, "bc_cash_out", 14, 2), (1, 29, "biometric_cluster", 10, 4), (1, 24, "apbs_desync", 5, None),
    (2, 25, "biometric_cluster", 15, 3), (2, 26, "fto_rejected", 13, 10), (2, 27, "bc_cash_out", 8, None),
    (3, 25, "apbs_desync", 16, 2), (3, 26, "biometric_cluster", 11, 5), (3, 27, "fto_rejected", 7, None),
]


def seed_history(db, now):
    for area_i, acct_j, scenario, days_ago, restore_days in HISTORY:
        code = AREAS[area_i][0]
        token = hashlib.sha256(f"synthetic:{area_i}:{acct_j}".encode()).hexdigest()
        account = db.get(AccountToken, token)
        bc = db.query(BCNode).filter_by(lgd_panchayat_code=code).first()
        first = now - timedelta(days=days_ago)
        inject_failures(db, account, bc, scenario, first)
        ticket = rules.evaluate_account(db, account, bc, evaluated_at=first + timedelta(hours=12), synthetic_history=True)
        if ticket and restore_days is not None:
            ev = success_event(db, ticket, at=first + timedelta(days=restore_days))
            close_ticket(db, ticket, ev)


def inject_failures(db, account, bc, scenario, first):
    spec = rules.SCENARIOS[scenario]
    for k in range(spec["attempts"]):
        db.add(TelemetryEvent(event_id=str(uuid4()), account_token_id=account.account_token_id, bc_id=bc.bc_id,
                              channel=spec["channel"], txn_type=spec["txn_type"], response_code=spec["fail_code"],
                              amount_inr=500, created_at=first + timedelta(hours=3 * k)))
    db.flush()


def success_event(db, ticket, at=None):
    spec = rules.SCENARIOS[ticket.root_cause_code]
    ev = TelemetryEvent(event_id=str(uuid4()), account_token_id=ticket.account_token_id, bc_id=ticket.assigned_bc_id,
                        channel=spec["success_channel"], txn_type=spec["success_txn_type"], response_code="00",
                        amount_inr=500, created_at=at or utcnow())
    db.add(ev)
    db.flush()
    return ev


def close_ticket(db, t, e):
    t.status = "RESOLVED_VERIFIED"
    t.verification_event_id = e.event_id
    t.resolved_at = e.created_at
    account = db.get(AccountToken, t.account_token_id)
    if rules.SCENARIOS[t.root_cause_code]["episode_type"] == "WITHDRAWAL":
        account.last_customer_txn_at = e.created_at
    else:
        account.last_dbt_credit_at = e.created_at
    # One restored service does not establish sustained meaningful usage.
    account.engagement_state = "PRE_DORMANT_RISK"


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
    yield

app = FastAPI(title="VittiyaSpandan synthetic pilot v2", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"], allow_methods=["*"], allow_headers=["*"])


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lgd_panchayat_code: str
    scenario_type: str = "biometric_cluster"


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verification_event_id: str


@app.get("/health")
def health():
    return {"status": "ok", "mode": "synthetic", "version": "v2"}


def ticket_view(t, now):
    deadline = t.sla_deadline_at
    breached = (t.resolved_at or now) > deadline
    return {"id": t.ticket_id, "area": t.lgd_panchayat_code, "token": t.account_token_id[:12], "cause": t.root_cause_code,
            "action": t.recommended_action, "status": t.status, "bc_id": t.assigned_bc_id, "created_at": t.created_at,
            "sla_deadline_at": deadline, "verification_event_id": t.verification_event_id,
            "episode_type": t.episode_type, "owner_type": t.owner_type, "rule_id": t.rule_id, "rule_reason": t.rule_reason,
            "regulatory_track": t.regulatory_track, "first_failure_at": t.first_failure_at, "failed_attempts": t.failed_attempts,
            "resolved_at": t.resolved_at, "sla_breached": breached, "escalation": "LDM review list" if breached and t.status == "OPEN" else None,
            "synthetic_history": bool(t.synthetic_history)}


@app.get("/api/v1/pilot")
def pilot(db: Session = Depends(get_db)):
    now = utcnow()
    areas = []
    for p in db.query(GeoPanchayat).all():
        accounts = db.query(AccountToken).filter_by(lgd_panchayat_code=p.lgd_panchayat_code).all()
        open_eps = db.query(InterventionTicket).filter_by(lgd_panchayat_code=p.lgd_panchayat_code, status="OPEN").count()
        stranded = sum(a.engagement_state == "FRICTION_STRANDED" for a in accounts)
        areas.append({"code": p.lgd_panchayat_code, "name": p.panchayat_name, "kind": p.block_name, "accounts": len(accounts),
                      "stranded": stranded, "open_episodes": open_eps,
                      "service_score": round(100 * (1 - stranded / max(len(accounts), 1)), 1)})
    tickets = [ticket_view(t, now) for t in db.query(InterventionTicket).order_by(InterventionTicket.created_at.desc()).all()]
    return {"mode": "synthetic", "areas": areas, "tickets": tickets,
            "bc": [{"id": b.bc_id, "cash": b.current_cash_float_inr, "area": b.lgd_panchayat_code} for b in db.query(BCNode).all()]}


@app.get("/api/v1/kpis")
def kpis(db: Session = Depends(get_db)):
    return compute_kpis(db, utcnow())


@app.get("/api/v1/rules")
def rule_catalogue():
    return {"tier": 1, "note": "Explainable review flags. Thresholds are proposal starting points, to be tuned with the partner bank in Phase 0.",
            "rules": rules.RULES}


@app.post("/api/v1/simulator/trigger")
def simulate(body: Scenario, db: Session = Depends(get_db)):
    if body.scenario_type not in rules.SCENARIOS:
        raise HTTPException(422, "Unknown scenario")
    accounts = db.query(AccountToken).filter_by(lgd_panchayat_code=body.lgd_panchayat_code).limit(5).all()
    if not accounts:
        raise HTTPException(404, "Unknown area")
    bc = db.query(BCNode).filter_by(lgd_panchayat_code=body.lgd_panchayat_code).first()
    now = utcnow()
    created, no_flag = 0, 0
    for idx, a in enumerate(accounts):
        if db.query(InterventionTicket).filter_by(account_token_id=a.account_token_id, status="OPEN").first():
            continue
        # backdate first failure 1-5 days so restoration time is meaningful in the demo
        inject_failures(db, a, bc, body.scenario_type, now - timedelta(days=idx + 1))
        t = rules.evaluate_account(db, a, bc, evaluated_at=now)
        if t:
            created += 1
        else:
            no_flag += 1
    audit(db, "SIMULATION", body.model_dump())
    db.commit()
    return {"tickets_created": created, "events_without_flag": no_flag}


@app.post("/api/v1/tickets/{ticket_id}/resolve")
def resolve(ticket_id: str, body: Evidence, db: Session = Depends(get_db)):
    t = db.get(InterventionTicket, ticket_id)
    if not t:
        raise HTTPException(404, "Unknown ticket")
    if t.status == "RESOLVED_VERIFIED":
        if t.verification_event_id == body.verification_event_id:
            return {"success": True}
        raise HTTPException(409, "Ticket already verified with different evidence")
    e = db.get(TelemetryEvent, body.verification_event_id)
    if not rules.evidence_matches(t, e):
        raise HTTPException(409, "Matching successful post-intervention evidence required")
    close_ticket(db, t, e)
    audit(db, "VERIFIED_RESOLUTION", {"ticket": ticket_id, "event": e.event_id})
    db.commit()
    return {"success": True}


@app.post("/api/v1/demo/{ticket_id}/success")
def demo_success(ticket_id: str, db: Session = Depends(get_db)):
    t = db.get(InterventionTicket, ticket_id)
    if not t:
        raise HTTPException(404, "Unknown ticket")
    ev = success_event(db, t)
    audit(db, "SYNTHETIC_SUCCESS", {"event": ev.event_id})
    db.commit()
    return {"event_id": ev.event_id}


@app.get("/api/v1/audit/verify")
def verify_audit(db: Session = Depends(get_db)):
    """Recompute the application-level hash chain. Detects edits relative to itself; not tamper-proof storage."""
    prev = "GENESIS"
    rows = db.query(AuditLedger).order_by(AuditLedger.log_id).all()
    for r in rows:
        if r.prev_log_hash != prev:
            return {"valid": False, "broken_at": r.log_id, "entries": len(rows)}
        prev = r.payload_hash
    return {"valid": True, "entries": len(rows)}
