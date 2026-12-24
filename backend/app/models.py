"""
VittiyaSpandan SQLAlchemy Models — 6 Core Tables.

All models are PII-free. Account identifiers use salted SHA-256 tokens.
Dates are UTC timezone-aware.
"""

from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Text, JSON,
    ForeignKey,
)
from app.database import Base


def _utcnow() -> datetime:
    """Return current UTC-aware datetime."""
    return datetime.now(timezone.utc)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Table 1: Geographic Panchayats
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class GeoPanchayat(Base):
    """Gram Panchayat entity with Micro FI-Index scores."""

    __tablename__ = "geo_panchayats"

    lgd_panchayat_code = Column(String(16), primary_key=True, index=True)
    panchayat_name = Column(String(128), nullable=False)
    block_name = Column(String(128), nullable=False)
    district_name = Column(String(128), nullable=False)
    state_name = Column(String(64), nullable=False, default="Uttar Pradesh")
    total_pmjdy_accounts = Column(Integer, nullable=False, default=0)
    female_account_ratio = Column(Float, nullable=False, default=0.0)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    micro_fi_access = Column(Float, nullable=False, default=0.0)
    micro_fi_usage = Column(Float, nullable=False, default=0.0)
    micro_fi_quality = Column(Float, nullable=False, default=0.0)
    micro_fi_composite = Column(Float, nullable=False, default=0.0)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Table 2: BC Agent Nodes
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class BCNode(Base):
    """Business Correspondent (BC) agent node with device capabilities and liquidity."""

    __tablename__ = "bc_nodes"

    bc_id = Column(String(24), primary_key=True, index=True)
    lgd_panchayat_code = Column(
        String(16), ForeignKey("geo_panchayats.lgd_panchayat_code"), nullable=False
    )
    sponsor_bank_iin = Column(String(12), nullable=False)
    corporate_bc_name = Column(String(128), nullable=False)
    agent_gender = Column(String(1), nullable=False, default="M")
    is_bank_sakhi = Column(Boolean, nullable=False, default=False)
    has_l1_fingerprint = Column(Boolean, nullable=False, default=True)
    has_iris_scanner = Column(Boolean, nullable=False, default=False)
    has_face_rd = Column(Boolean, nullable=False, default=False)
    current_cash_float_inr = Column(Float, nullable=False, default=0.0)
    predicted_72h_demand_inr = Column(Float, nullable=False, default=0.0)
    last_heartbeat_at = Column(DateTime, nullable=True)
    uptime_7d_pct = Column(Float, nullable=False, default=0.0)
    status = Column(String(20), nullable=False, default="ACTIVE")
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Table 3: Account Tokens (Pseudonymous — ZERO PII)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class AccountToken(Base):
    """
    Pseudonymous account record — NO Aadhaar, NO name, NO phone number.

    account_token_id is a salted SHA-256 hash of the real account number.
    """

    __tablename__ = "account_tokens"

    account_token_id = Column(String(64), primary_key=True, index=True)
    lgd_panchayat_code = Column(
        String(16), ForeignKey("geo_panchayats.lgd_panchayat_code"), nullable=False
    )
    issuer_bank_iin = Column(String(12), nullable=False)
    gender_cohort = Column(String(1), nullable=False, default="M")
    age_band = Column(String(16), nullable=False, default="31-50")
    occupation_cohort = Column(String(32), nullable=False, default="FARMER")
    npci_mapper_seeded = Column(Boolean, nullable=False, default=True)
    kyc_hold_flag = Column(Boolean, nullable=False, default=False)
    last_customer_txn_at = Column(DateTime, nullable=True)
    last_dbt_credit_at = Column(DateTime, nullable=True)
    dbt_retention_ratio_30d = Column(Float, nullable=False, default=0.0)
    engagement_state = Column(String(24), nullable=False, default="TRULY_ACTIVE")
    hazard_score_90d = Column(Float, nullable=False, default=0.0)
    primary_friction_cause = Column(String(32), nullable=True)
    shap_explanation_json = Column(JSON, nullable=True)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Table 4: Telemetry Events
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TelemetryEvent(Base):
    """Individual DPI telemetry event — AePS, APBS, UPI, Micro ATM, CBS."""

    __tablename__ = "telemetry_events"

    event_id = Column(String(36), primary_key=True, index=True)
    account_token_id = Column(
        String(64), ForeignKey("account_tokens.account_token_id"), nullable=False
    )
    bc_id = Column(String(24), ForeignKey("bc_nodes.bc_id"), nullable=True)
    channel = Column(String(16), nullable=False)
    txn_type = Column(String(24), nullable=False)
    response_code = Column(String(16), nullable=False)
    amount_inr = Column(Float, nullable=False, default=0.0)
    created_at = Column(DateTime, nullable=False, default=_utcnow)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Table 5: Intervention Tickets
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class InterventionTicket(Base):
    """Field intervention ticket routed to a BC agent."""

    __tablename__ = "intervention_tickets"

    ticket_id = Column(String(36), primary_key=True, index=True)
    account_token_id = Column(
        String(64), ForeignKey("account_tokens.account_token_id"), nullable=False
    )
    lgd_panchayat_code = Column(
        String(16), ForeignKey("geo_panchayats.lgd_panchayat_code"), nullable=False
    )
    assigned_bc_id = Column(
        String(24), ForeignKey("bc_nodes.bc_id"), nullable=False
    )
    root_cause_code = Column(String(32), nullable=False)
    recommended_action = Column(Text, nullable=False)
    required_modality = Column(String(24), nullable=False)
    priority_score = Column(Float, nullable=False, default=0.0)
    status = Column(String(20), nullable=False, default="OPEN")
    sla_deadline_at = Column(DateTime, nullable=False)
    resolved_at = Column(DateTime, nullable=True)
    verification_event_id = Column(String(36), nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow)
    # v2: service-episode fields (one ticket = one service episode)
    episode_type = Column(String(24), nullable=True)      # WITHDRAWAL | DBT_CREDIT | WAGE_PAYMENT
    owner_type = Column(String(24), nullable=True)        # BC | BANK_BRANCH | SCHEME_OFFICIAL
    rule_id = Column(String(8), nullable=True)            # Tier-1 rule that raised the flag
    rule_reason = Column(Text, nullable=True)             # plain-language explanation
    regulatory_track = Column(String(32), nullable=True)  # RBI_TAT_REVIEW | SCHEME_RECORD | FIELD_SUPPORT
    first_failure_at = Column(DateTime, nullable=True)    # restoration clock starts here
    failed_attempts = Column(Integer, nullable=True)
    synthetic_history = Column(Boolean, nullable=False, default=False)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Table 6: Audit Ledger (Append-Only Hash Chain)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class AuditLedger(Base):
    """Append-only audit log with hash-chained integrity."""

    __tablename__ = "audit_ledger"

    log_id = Column(Integer, primary_key=True, autoincrement=True)
    actor_id = Column(String(64), nullable=False)
    action_type = Column(String(48), nullable=False)
    payload_hash = Column(String(64), nullable=False)
    prev_log_hash = Column(String(64), nullable=False, default="GENESIS")
    created_at = Column(DateTime, nullable=False, default=_utcnow)
