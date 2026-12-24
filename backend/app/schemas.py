"""
VittiyaSpandan Pydantic Schemas — Request / Response models.

All schemas enforce zero-PII constraints; only pseudonymous tokens are exchanged.
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Telemetry
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TelemetryEventIn(BaseModel):
    """Single telemetry event ingestion payload."""

    account_token_id: str = Field(..., max_length=64)
    bc_id: Optional[str] = Field(None, max_length=24)
    channel: str = Field(..., max_length=16, description="AEPS | APBS_DBT | UPI | MICRO_ATM | CBS_HOLD")
    txn_type: str = Field(
        ..., max_length=24,
        description="CASH_WITHDRAWAL | DBT_CREDIT | BALANCE_ENQUIRY | P2M_PAYMENT | EKYC_UPDATE",
    )
    response_code: str = Field(
        ..., max_length=16,
        description="00 | U3 | 300 | 51 | 57 | 91 | 330 | APBS_IIN_DESYNC",
    )
    amount_inr: float = Field(0.0, ge=0.0)
    created_at: Optional[datetime] = None


class BulkTelemetryIn(BaseModel):
    """Bulk ingestion wrapper."""

    events: list[TelemetryEventIn]


class TelemetryEventOut(BaseModel):
    """Telemetry event response."""

    event_id: str
    account_token_id: str
    bc_id: Optional[str] = None
    channel: str
    txn_type: str
    response_code: str
    amount_inr: float
    created_at: datetime

    class Config:
        from_attributes = True


class TelemetryIngestResponse(BaseModel):
    """Response after bulk telemetry ingestion."""

    events_processed: int
    accounts_rescored: int
    tickets_generated: int


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Account Token
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class AccountTokenOut(BaseModel):
    """Pseudonymous account with hazard score, engagement state, SHAP explanation."""

    account_token_id: str
    lgd_panchayat_code: str
    issuer_bank_iin: str
    gender_cohort: str
    age_band: str
    occupation_cohort: str
    npci_mapper_seeded: bool
    kyc_hold_flag: bool
    last_customer_txn_at: Optional[datetime] = None
    last_dbt_credit_at: Optional[datetime] = None
    dbt_retention_ratio_30d: float
    engagement_state: str
    hazard_score_90d: float
    primary_friction_cause: Optional[str] = None
    shap_explanation_json: Optional[dict] = None

    class Config:
        from_attributes = True


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# BC Node
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class BCNodeOut(BaseModel):
    """BC agent node with liquidity forecast."""

    bc_id: str
    lgd_panchayat_code: str
    sponsor_bank_iin: str
    corporate_bc_name: str
    agent_gender: str
    is_bank_sakhi: bool
    has_l1_fingerprint: bool
    has_iris_scanner: bool
    has_face_rd: bool
    current_cash_float_inr: float
    predicted_72h_demand_inr: float
    last_heartbeat_at: Optional[datetime] = None
    uptime_7d_pct: float
    status: str
    latitude: float
    longitude: float

    class Config:
        from_attributes = True


class LiquidityForecastOut(BaseModel):
    """72-hour cash demand forecast for a panchayat."""

    lgd_panchayat_code: str
    panchayat_name: str
    total_dbt_inflow_estimate: float
    pass_through_ratio: float
    cash_demand_p50: float
    cash_demand_p90: float
    total_bc_float_available: float
    shortfall_amount: float
    alert_level: str = Field(description="GREEN | AMBER | RED | CRITICAL")
    bc_details: list[BCNodeOut]


class ZombieBCAlertOut(BaseModel):
    """Zombie BC detection result."""

    block_name: str
    zombie_bcs: list[BCNodeOut]
    total_affected_accounts: int


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Intervention Tickets
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class InterventionTicketOut(BaseModel):
    """Field intervention ticket."""

    ticket_id: str
    account_token_id: str
    lgd_panchayat_code: str
    assigned_bc_id: str
    root_cause_code: str
    recommended_action: str
    required_modality: str
    priority_score: float
    status: str
    sla_deadline_at: datetime
    resolved_at: Optional[datetime] = None
    verification_event_id: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class TicketResolveIn(BaseModel):
    """Payload to resolve an intervention ticket."""

    verification_event_id: str = Field(
        ..., description="event_id of the Code-00 success transaction that verifies resolution"
    )
    resolution_notes: Optional[str] = None


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Governance / FI-Index
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class PanchayatOut(BaseModel):
    """Panchayat with FI-Index."""

    lgd_panchayat_code: str
    panchayat_name: str
    block_name: str
    district_name: str
    state_name: str
    total_pmjdy_accounts: int
    female_account_ratio: float
    latitude: float
    longitude: float
    micro_fi_access: float
    micro_fi_usage: float
    micro_fi_quality: float
    micro_fi_composite: float

    class Config:
        from_attributes = True


class GovernanceFIIndexOut(BaseModel):
    """Block / Panchayat level Micro FI-Index with GeoJSON features."""

    district_name: str
    block_name: Optional[str] = None
    panchayats: list[PanchayatOut]
    block_average_fi: float
    geojson_features: list[dict]


class BankSLAEntry(BaseModel):
    """Bank-wise SLA leaderboard entry."""

    sponsor_bank_iin: str
    bank_name: str
    total_tickets: int
    resolved_within_sla: int
    sla_compliance_pct: float
    avg_resolution_hours: Optional[float] = None


class AccountabilitySLAOut(BaseModel):
    """Bank-wise SLA leaderboard response."""

    leaderboard: list[BankSLAEntry]


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Simulation
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class SimulationTriggerIn(BaseModel):
    """Trigger a ground scenario simulation."""

    scenario_type: str = Field(
        ...,
        description="dbt_wave | switch_outage | biometric_cluster | apbs_desync | bc_cash_out",
    )
    lgd_panchayat_code: str = Field(..., max_length=16)
    intensity: float = Field(1.0, ge=0.1, le=5.0, description="Severity multiplier")


class SimulationResultOut(BaseModel):
    """Simulation outcome."""

    scenario_type: str
    events_generated: int
    accounts_affected: int
    tickets_created: int
    fi_index_delta: Optional[float] = None


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Voice / IVR
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class VoiceAlertPreviewOut(BaseModel):
    """Vernacular IVR voice script preview."""

    ticket_id: str
    language: str
    root_cause_code: str
    script_text: str
    estimated_duration_seconds: int


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Cohort Analytics
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class CohortBreakdown(BaseModel):
    """Engagement state breakdown for a cohort."""

    cohort_label: str
    total_accounts: int
    truly_active: int
    pass_through: int
    friction_stranded: int
    pre_dormant_risk: int
    inoperative_24m: int
    avg_hazard_score: float


class CohortAnalyticsOut(BaseModel):
    """Cohort-level analytics response."""

    lgd_panchayat_code: Optional[str] = None
    block_name: Optional[str] = None
    by_gender: list[CohortBreakdown]
    by_occupation: list[CohortBreakdown]
    by_age_band: list[CohortBreakdown]
