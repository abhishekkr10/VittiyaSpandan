"""Tier-1 explainable rules, owner routing and evidence matching (v2).

A rule creates a *review flag*: it never decides a cause, blocks a payment or replaces a
statutory complaint route. The response codes below are SYNTHETIC labels; a real deployment
needs the partner bank's approved code dictionary.
"""
from datetime import timedelta
from uuid import uuid4
from app.models import TelemetryEvent, InterventionTicket

# Thresholds are the proposal's starting points, to be tuned with the partner bank in Phase 0.
RULES = [
    {"id": "R1", "name": "Repeated withdrawal failure", "status": "evaluated",
     "condition": ">= 3 failed AePS / micro-ATM withdrawal attempts by one account within 14 days",
     "owner": "BC first; bank branch if unresolved", "sla_days": 2, "track": "FIELD_SUPPORT"},
    {"id": "R2", "name": "DBT credit exception", "status": "evaluated",
     "condition": "APBS / DBT credit returned or failed; escalates if unresolved > 7 days",
     "owner": "Bank branch (seeding, mapper, account status)", "sla_days": 7, "track": "RBI_TAT_REVIEW"},
    {"id": "R3", "name": "Wage payment rejected", "status": "evaluated",
     "condition": "MGNREGA wage transaction rejected or pending; escalates if unresolved > 7 days",
     "owner": "Authorised scheme payment official (block)", "sla_days": 7, "track": "SCHEME_RECORD"},
    {"id": "R4", "name": "Long inactivity", "status": "catalogue only in v2",
     "condition": "No customer-initiated activity for 180 days",
     "owner": "BC outreach (consent-based)", "sla_days": 14, "track": "FIELD_SUPPORT"},
]
RULE_BY_ID = {r["id"]: r for r in RULES}

SCENARIOS = {
    "biometric_cluster": {"rule": "R1", "episode_type": "WITHDRAWAL", "owner_type": "BC",
                          "channel": "AEPS", "txn_type": "CASH_WITHDRAWAL", "fail_code": "DEMO_BIO_FAIL", "attempts": 3,
                          "success_channel": "AEPS", "success_txn_type": "CASH_WITHDRAWAL",
                          "action": "BC to retry with an alternate authentication modality offered by the bank; if it fails again, refer to the branch for biometric / KYC update."},
    "bc_cash_out": {"rule": "R1", "episode_type": "WITHDRAWAL", "owner_type": "BC",
                    "channel": "AEPS", "txn_type": "CASH_WITHDRAWAL", "fail_code": "DEMO_CASH_UNAVAILABLE", "attempts": 3,
                    "success_channel": "AEPS", "success_txn_type": "CASH_WITHDRAWAL",
                    "action": "BC or corporate BC to restore cash float; customer informed of the next available slot."},
    "apbs_desync": {"rule": "R2", "episode_type": "DBT_CREDIT", "owner_type": "BANK_BRANCH",
                    "channel": "APBS", "txn_type": "APBS_DBT", "fail_code": "DEMO_APBS_RETURN", "attempts": 1,
                    "success_channel": "APBS", "success_txn_type": "APBS_DBT",
                    "action": "Branch to check Aadhaar seeding, NPCI mapper and account status; customer told the reason. Statutory complaint routes stay open."},
    "fto_rejected": {"rule": "R3", "episode_type": "WAGE_PAYMENT", "owner_type": "SCHEME_OFFICIAL",
                     "channel": "APBS", "txn_type": "WAGE_CREDIT", "fail_code": "DEMO_FTO_REJECTED", "attempts": 1,
                     "success_channel": "APBS", "success_txn_type": "WAGE_CREDIT",
                     "action": "Scheme payment official to correct the beneficiary record and regenerate the payment; worker told the reason."},
}
# Accepted evidence per episode type: (channels, transaction types)
EVIDENCE = {
    "WITHDRAWAL": ({"AEPS", "MICRO_ATM"}, {"CASH_WITHDRAWAL"}),
    "DBT_CREDIT": ({"APBS"}, {"APBS_DBT", "DBT_CREDIT"}),
    "WAGE_PAYMENT": ({"APBS"}, {"WAGE_CREDIT"}),
}
FAIL_CODES = {s["fail_code"]: k for k, s in SCENARIOS.items()}
WINDOW = timedelta(days=14)


def evaluate_account(db, account, bc, evaluated_at, synthetic_history=False):
    """Apply Tier-1 rules to one account's recent failures. Returns a new ticket or None."""
    if db.query(InterventionTicket).filter_by(account_token_id=account.account_token_id, status="OPEN").first():
        return None
    recent = (db.query(TelemetryEvent)
              .filter(TelemetryEvent.account_token_id == account.account_token_id,
                      TelemetryEvent.response_code != "00",
                      TelemetryEvent.created_at >= evaluated_at - WINDOW,
                      TelemetryEvent.created_at <= evaluated_at)
              .order_by(TelemetryEvent.created_at).all())
    # only failures after the last verified closure belong to a new episode
    last_closed = (db.query(InterventionTicket)
                   .filter_by(account_token_id=account.account_token_id, status="RESOLVED_VERIFIED")
                   .order_by(InterventionTicket.resolved_at.desc()).first())
    if last_closed:
        recent = [e for e in recent if e.created_at > last_closed.resolved_at]
    by_scenario = {}
    for e in recent:
        key = FAIL_CODES.get(e.response_code)
        if key:
            by_scenario.setdefault(key, []).append(e)
    for key, events in by_scenario.items():
        spec = SCENARIOS[key]
        rule = RULE_BY_ID[spec["rule"]]
        needed = 3 if rule["id"] == "R1" else 1
        if len(events) < needed:
            continue
        first = events[0].created_at
        what = {"WITHDRAWAL": "AePS withdrawal attempts", "DBT_CREDIT": "DBT credit via APBS",
                "WAGE_PAYMENT": "MGNREGA wage credit"}[spec["episode_type"]]
        reason = f"{rule['id']} · {len(events)} failed {what} since {first:%d %b}. Rule: {rule['condition']}."
        t = InterventionTicket(
            ticket_id=str(uuid4()), account_token_id=account.account_token_id,
            lgd_panchayat_code=account.lgd_panchayat_code, assigned_bc_id=bc.bc_id,
            root_cause_code=key, recommended_action=spec["action"],
            required_modality=spec["owner_type"], priority_score=min(1.0, .3 + .2 * len(events)),
            status="OPEN", created_at=evaluated_at, sla_deadline_at=first + timedelta(days=rule["sla_days"]),
            episode_type=spec["episode_type"], owner_type=spec["owner_type"], rule_id=rule["id"], rule_reason=reason,
            regulatory_track=rule["track"], first_failure_at=first, failed_attempts=len(events),
            synthetic_history=synthetic_history)
        db.add(t)
        account.engagement_state = "FRICTION_STRANDED"
        account.primary_friction_cause = key
        db.flush()
        return t
    return None


def evidence_matches(ticket, event):
    if event is None or event.account_token_id != ticket.account_token_id or event.response_code != "00":
        return False
    if event.created_at <= ticket.created_at:
        return False
    episode = ticket.episode_type or SCENARIOS[ticket.root_cause_code]["episode_type"]
    channels, types = EVIDENCE[episode]
    return event.channel in channels and event.txn_type in types
