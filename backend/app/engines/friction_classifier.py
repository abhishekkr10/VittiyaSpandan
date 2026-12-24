"""
Root-Cause Attribution & Smart Ticket Router.

Classifies the primary friction cause for accounts experiencing failures
and generates intervention tickets routed to the nearest capable BC agent.
"""

import math
import uuid
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import and_

from app.models import TelemetryEvent, AccountToken, BCNode, InterventionTicket, GeoPanchayat
from app.config import settings


# ── Root-cause rule definitions ──────────────────────────────────────

ROOT_CAUSE_RULES = {
    "BIOMETRIC_WEAR_U3": {
        "error_codes": {"U3", "300", "330"},
        "min_errors": 2,
        "target_cohorts": {"age_bands": {"51-65", "65+"}, "occupations": {"MANUAL_LABOUR", "ELDERLY"}},
        "modality": "FACE_RD_ROVER",
        "action": (
            "Deploy Face-RD biometric rover to enable face-authentication for account holder "
            "with worn fingerprints. Bank Sakhi to conduct assisted re-authentication."
        ),
    },
    "MAPPER_IIN_DESYNC": {
        "error_codes": {"APBS_IIN_DESYNC"},
        "min_errors": 1,
        "target_cohorts": None,
        "modality": "EKYC_MAPPER_SEED",
        "action": (
            "Initiate NPCI mapper seeding to resolve IIN desynchronization. "
            "BC agent to perform eKYC-based mapper linkage at doorstep."
        ),
    },
    "KYC_FREEZE_57": {
        "error_codes": {"57"},
        "min_errors": 1,
        "target_cohorts": None,
        "modality": "EKYC_MAPPER_SEED",
        "action": (
            "KYC freeze detected (Error 57). BC agent to assist with full eKYC update "
            "and submit re-verification to lift account freeze."
        ),
    },
    "REVERSAL_PENDING_91": {
        "error_codes": {"91"},
        "min_errors": 2,
        "target_cohorts": None,
        "modality": "IRIS_SCAN",
        "action": (
            "Multiple Error 91 (switch timeout) reversals pending. Escalate to sponsor bank "
            "for reversal processing. BC to verify account balance and re-attempt transaction."
        ),
    },
    "PASS_THROUGH_NUDGE": {
        "error_codes": set(),
        "min_errors": 0,
        "target_cohorts": None,
        "modality": "VOICE_UPI_ONBOARD",
        "action": (
            "Account identified as pass-through conduit (instant full withdrawal of DBT). "
            "Bank Sakhi to conduct UPI Lite / Voice-UPI onboarding for digital payments awareness."
        ),
    },
}


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Haversine distance between two coordinates in kilometres."""
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2))
        * math.sin(dlon / 2) ** 2
    )
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def classify_root_cause(
    account_token_id: str, db: Session
) -> tuple[str, str, str] | None:
    """
    Analyze recent error patterns for an account and determine root cause.

    Returns:
        (root_cause_code, recommended_action, required_modality) or None if no friction found.
    """
    now = datetime.now(timezone.utc)
    window_30d = now - timedelta(days=30)

    account = db.query(AccountToken).filter(
        AccountToken.account_token_id == account_token_id
    ).first()
    if account is None:
        return None

    # ── Fetch recent failed events ────────────────────────────────────
    failed_events = (
        db.query(TelemetryEvent)
        .filter(
            and_(
                TelemetryEvent.account_token_id == account_token_id,
                TelemetryEvent.created_at >= window_30d,
                TelemetryEvent.response_code != "00",
            )
        )
        .all()
    )

    error_code_counts: dict[str, int] = {}
    for ev in failed_events:
        code = ev.response_code
        error_code_counts[code] = error_code_counts.get(code, 0) + 1

    # ── Rule-based classification (priority order) ────────────────────

    # 1. BIOMETRIC_WEAR_U3
    rule = ROOT_CAUSE_RULES["BIOMETRIC_WEAR_U3"]
    bio_errors = sum(error_code_counts.get(c, 0) for c in rule["error_codes"])
    cohort_match = (
        account.age_band in rule["target_cohorts"]["age_bands"]
        or account.occupation_cohort in rule["target_cohorts"]["occupations"]
    )
    if bio_errors >= rule["min_errors"] and cohort_match:
        return "BIOMETRIC_WEAR_U3", rule["action"], rule["modality"]

    # 2. MAPPER_IIN_DESYNC
    rule = ROOT_CAUSE_RULES["MAPPER_IIN_DESYNC"]
    desync_errors = sum(error_code_counts.get(c, 0) for c in rule["error_codes"])
    if desync_errors >= rule["min_errors"]:
        return "MAPPER_IIN_DESYNC", rule["action"], rule["modality"]

    # 3. KYC_FREEZE_57
    rule = ROOT_CAUSE_RULES["KYC_FREEZE_57"]
    kyc_errors = sum(error_code_counts.get(c, 0) for c in rule["error_codes"])
    if kyc_errors >= rule["min_errors"] or account.kyc_hold_flag:
        return "KYC_FREEZE_57", rule["action"], rule["modality"]

    # 4. REVERSAL_PENDING_91
    rule = ROOT_CAUSE_RULES["REVERSAL_PENDING_91"]
    switch_errors = sum(error_code_counts.get(c, 0) for c in rule["error_codes"])
    if switch_errors >= rule["min_errors"]:
        return "REVERSAL_PENDING_91", rule["action"], rule["modality"]

    # 5. PASS_THROUGH_NUDGE (engagement state based)
    if account.engagement_state == "PASS_THROUGH":
        rule = ROOT_CAUSE_RULES["PASS_THROUGH_NUDGE"]
        return "PASS_THROUGH_NUDGE", rule["action"], rule["modality"]

    # ── General biometric errors without cohort match ─────────────────
    if bio_errors >= 2:
        rule = ROOT_CAUSE_RULES["BIOMETRIC_WEAR_U3"]
        return "BIOMETRIC_WEAR_U3", rule["action"], rule["modality"]

    return None


def _find_nearest_capable_bc(
    lgd_panchayat_code: str,
    required_modality: str,
    db: Session,
) -> BCNode | None:
    """
    Find the nearest ACTIVE BC agent that has the hardware for the required modality.
    Falls back to any active BC if no hardware match is found.
    """
    # Capability requirements per modality
    modality_hw = {
        "FACE_RD_ROVER": "has_face_rd",
        "IRIS_SCAN": "has_iris_scanner",
        "EKYC_MAPPER_SEED": "has_l1_fingerprint",
        "VOICE_UPI_ONBOARD": "has_l1_fingerprint",
    }

    panchayat = db.query(GeoPanchayat).filter(
        GeoPanchayat.lgd_panchayat_code == lgd_panchayat_code
    ).first()
    if panchayat is None:
        return None

    # All active BCs in the same panchayat first, then same block
    bcs = (
        db.query(BCNode)
        .filter(BCNode.status == "ACTIVE")
        .all()
    )
    if not bcs:
        # Fallback: any BC regardless of status
        bcs = db.query(BCNode).all()
    if not bcs:
        return None

    hw_field = modality_hw.get(required_modality)

    # Score BCs: prefer same panchayat, then correct hardware, then distance
    def bc_score(bc: BCNode) -> tuple[int, int, float]:
        same_panchayat = 0 if bc.lgd_panchayat_code == lgd_panchayat_code else 1
        has_hw = 0 if (hw_field and getattr(bc, hw_field, False)) else 1
        dist = _haversine_km(panchayat.latitude, panchayat.longitude, bc.latitude, bc.longitude)
        return (same_panchayat, has_hw, dist)

    bcs.sort(key=bc_score)
    return bcs[0]


def generate_intervention_ticket(
    account_token_id: str,
    root_cause_code: str,
    recommended_action: str,
    required_modality: str,
    db: Session,
) -> InterventionTicket | None:
    """
    Create an intervention ticket for a friction-stranded account.
    Routes to the nearest BC with required hardware capabilities.
    Sets a 48-hour SLA deadline.

    Returns:
        InterventionTicket ORM instance, or None if no BC is available.
    """
    account = db.query(AccountToken).filter(
        AccountToken.account_token_id == account_token_id
    ).first()
    if account is None:
        return None

    bc = _find_nearest_capable_bc(
        account.lgd_panchayat_code, required_modality, db
    )
    if bc is None:
        return None

    now = datetime.now(timezone.utc)
    sla_deadline = now + timedelta(hours=settings.TICKET_SLA_HOURS)

    # Priority score: higher hazard + more errors = higher priority
    priority = (account.hazard_score_90d or 0.0) * 100.0
    if root_cause_code == "BIOMETRIC_WEAR_U3":
        priority += 20.0
    elif root_cause_code == "KYC_FREEZE_57":
        priority += 15.0
    elif root_cause_code == "REVERSAL_PENDING_91":
        priority += 25.0
    elif root_cause_code == "MAPPER_IIN_DESYNC":
        priority += 18.0

    ticket = InterventionTicket(
        ticket_id=str(uuid.uuid4()),
        account_token_id=account_token_id,
        lgd_panchayat_code=account.lgd_panchayat_code,
        assigned_bc_id=bc.bc_id,
        root_cause_code=root_cause_code,
        recommended_action=recommended_action,
        required_modality=required_modality,
        priority_score=round(priority, 2),
        status="OPEN",
        sla_deadline_at=sla_deadline,
        created_at=now,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    # Update account primary friction cause
    account.primary_friction_cause = root_cause_code
    db.commit()

    return ticket
