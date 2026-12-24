"""Restoration-time KPIs (v2).

Restoration time = first failure -> independently verified successful service of the same type.
Open episodes are right-censored at 'now', so the median is a Kaplan-Meier estimate rather than an
average of closed cases only (which would hide the slowest, still-open cases).
On synthetic data these numbers demonstrate the computation only; they are not findings.
"""
from app.models import InterventionTicket

OWNERS = ["BC", "BANK_BRANCH", "SCHEME_OFFICIAL"]
EPISODES = ["WITHDRAWAL", "DBT_CREDIT", "WAGE_PAYMENT"]


def kaplan_meier(durations):
    """durations: list of (days, observed_bool). Returns (curve, median or None)."""
    pts = sorted(durations)
    at_risk = len(pts)
    surv = 1.0
    curve = [{"day": 0.0, "still_unresolved": 1.0}]
    median = None
    i = 0
    while i < len(pts):
        t = pts[i][0]
        deaths = sum(1 for d, o in pts if d == t and o)
        ties = sum(1 for d, _ in pts if d == t)
        if deaths:
            surv *= (1 - deaths / at_risk)
            curve.append({"day": round(t, 2), "still_unresolved": round(surv, 4)})
            if median is None and surv <= 0.5:
                median = round(t, 1)
        at_risk -= ties
        i += ties
    return curve, median


def _days(a, b):
    return max((b - a).total_seconds() / 86400, 0.0)


def compute_kpis(db, now):
    tickets = db.query(InterventionTicket).filter(InterventionTicket.first_failure_at.isnot(None)).all()

    def summarise(group):
        durations, breaches, attempts = [], 0, []
        for t in group:
            end = t.resolved_at if t.status == "RESOLVED_VERIFIED" else now
            durations.append((_days(t.first_failure_at, end), t.status == "RESOLVED_VERIFIED"))
            if end > t.sla_deadline_at:
                breaches += 1
            attempts.append(t.failed_attempts or 0)
        curve, median = kaplan_meier(durations) if durations else ([], None)
        return {"episodes": len(group),
                "open": sum(1 for t in group if t.status == "OPEN"),
                "verified_restored": sum(1 for t in group if t.status == "RESOLVED_VERIFIED"),
                "median_restoration_days": median,
                "sla_breaches": breaches,
                "open_past_sla": sum(1 for t in group if t.status == "OPEN" and now > t.sla_deadline_at),
                "avg_failed_attempts": round(sum(attempts) / len(attempts), 1) if attempts else None,
                "curve": curve}

    overall = summarise(tickets)
    return {
        "mode": "synthetic",
        "definition": "Restoration time: first failure to verified successful service of the same type. Kaplan-Meier median; open episodes censored at now.",
        "overall": overall,
        "by_episode": {e: summarise([t for t in tickets if t.episode_type == e]) for e in EPISODES},
        "by_owner": {o: summarise([t for t in tickets if t.owner_type == o]) for o in OWNERS},
        "escalations": [{"id": t.ticket_id, "area": t.lgd_panchayat_code, "owner": t.owner_type, "episode": t.episode_type,
                         "days_open": round(_days(t.first_failure_at, now), 1)}
                        for t in tickets if t.status == "OPEN" and now > t.sla_deadline_at],
    }
