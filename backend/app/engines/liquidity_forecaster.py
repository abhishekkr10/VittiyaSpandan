"""
Spatio-Temporal BC Liquidity Demand Forecaster.

Predicts 72-hour cash demand at the panchayat level based on scheduled DBT
inflows, historical pass-through ratios, and current BC float positions.
Also detects zombie (offline/inactive) BC nodes.
"""

from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import and_, func

from app.models import (
    GeoPanchayat, BCNode, AccountToken, TelemetryEvent,
)
from app.config import settings


def forecast_bc_demand(
    lgd_panchayat_code: str,
    dbt_date: datetime | None,
    db: Session,
) -> dict:
    """
    Forecast 72-hour cash demand for a panchayat based on DBT credit volume
    and historical withdrawal patterns.

    Args:
        lgd_panchayat_code: Panchayat LGD code
        dbt_date: Expected DBT credit date (if None, uses today)
        db: Database session

    Returns:
        Dict with forecast details: shortfall, alert level, BC details, etc.
    """
    now = datetime.now(timezone.utc)
    if dbt_date is None:
        dbt_date = now

    panchayat = db.query(GeoPanchayat).filter(
        GeoPanchayat.lgd_panchayat_code == lgd_panchayat_code
    ).first()
    if panchayat is None:
        return {
            "lgd_panchayat_code": lgd_panchayat_code,
            "panchayat_name": "UNKNOWN",
            "total_dbt_inflow_estimate": 0.0,
            "pass_through_ratio": 0.0,
            "cash_demand_p50": 0.0,
            "cash_demand_p90": 0.0,
            "total_bc_float_available": 0.0,
            "shortfall_amount": 0.0,
            "alert_level": "GREEN",
            "bc_details": [],
        }

    # ── Step 1: Estimate DBT inflow ──────────────────────────────────
    # Count accounts in this panchayat that receive DBT
    accounts = (
        db.query(AccountToken)
        .filter(AccountToken.lgd_panchayat_code == lgd_panchayat_code)
        .all()
    )

    dbt_accounts = [a for a in accounts if a.last_dbt_credit_at is not None]
    total_accounts = len(accounts)

    # Average DBT amount from historical telemetry
    window_90d = now - timedelta(days=90)
    dbt_events = (
        db.query(TelemetryEvent)
        .join(AccountToken, TelemetryEvent.account_token_id == AccountToken.account_token_id)
        .filter(
            and_(
                AccountToken.lgd_panchayat_code == lgd_panchayat_code,
                TelemetryEvent.txn_type == "DBT_CREDIT",
                TelemetryEvent.response_code == "00",
                TelemetryEvent.created_at >= window_90d,
            )
        )
        .all()
    )

    if dbt_events:
        avg_dbt_amount = sum(e.amount_inr for e in dbt_events) / len(dbt_events)
        total_dbt_estimate = avg_dbt_amount * len(dbt_accounts)
    else:
        # Fallback: assume ₹1,500 avg per DBT account (typical PMJDY)
        avg_dbt_amount = 1500.0
        total_dbt_estimate = avg_dbt_amount * len(dbt_accounts)

    # ── Step 2: Compute pass-through ratio ────────────────────────────
    pass_through_accounts = [
        a for a in accounts if a.engagement_state == "PASS_THROUGH"
    ]
    pass_through_ratio = (
        len(pass_through_accounts) / total_accounts if total_accounts > 0 else 0.0
    )

    # ── Step 3: Compute P50 and P90 quantile cash demands ────────────
    # P50: pass_through_ratio * total_dbt * 0.90 (90% withdrawal)
    # P90: adds safety margin for spike demand
    cash_demand_base = total_dbt_estimate * pass_through_ratio * 0.90
    # Additional demand from active accounts doing withdrawals
    active_withdrawal_demand = total_dbt_estimate * (1 - pass_through_ratio) * 0.30

    cash_demand_p50 = cash_demand_base + active_withdrawal_demand
    cash_demand_p90 = cash_demand_p50 * 1.45  # 45% spike buffer for P90

    # ── Step 4: Get current BC float ─────────────────────────────────
    bcs = (
        db.query(BCNode)
        .filter(BCNode.lgd_panchayat_code == lgd_panchayat_code)
        .all()
    )

    active_bcs = [bc for bc in bcs if bc.status == "ACTIVE"]
    total_bc_float = sum(bc.current_cash_float_inr for bc in active_bcs)

    # ── Step 5: Compute shortfall ────────────────────────────────────
    shortfall = max(0.0, cash_demand_p90 - total_bc_float)

    # ── Step 6: Alert level ──────────────────────────────────────────
    if total_bc_float <= 0 or (shortfall > 0 and total_bc_float < cash_demand_p50 * 0.30):
        alert_level = "CRITICAL"
    elif shortfall > cash_demand_p50 * 0.50:
        alert_level = "RED"
    elif shortfall > 0:
        alert_level = "AMBER"
    else:
        alert_level = "GREEN"

    # Update BC predicted demand
    if active_bcs:
        per_bc_demand = cash_demand_p90 / len(active_bcs)
        for bc in active_bcs:
            bc.predicted_72h_demand_inr = round(per_bc_demand, 2)
        db.commit()

    return {
        "lgd_panchayat_code": lgd_panchayat_code,
        "panchayat_name": panchayat.panchayat_name,
        "total_dbt_inflow_estimate": round(total_dbt_estimate, 2),
        "pass_through_ratio": round(pass_through_ratio, 4),
        "cash_demand_p50": round(cash_demand_p50, 2),
        "cash_demand_p90": round(cash_demand_p90, 2),
        "total_bc_float_available": round(total_bc_float, 2),
        "shortfall_amount": round(shortfall, 2),
        "alert_level": alert_level,
        "bc_details": bcs,
    }


def detect_zombie_bcs(block_name: str, db: Session) -> dict:
    """
    Detect zombie BC nodes in a block — agents with no heartbeat in 7+ days
    or uptime below 20%.

    Args:
        block_name: Block name to scan
        db: Database session

    Returns:
        Dict with zombie BC list and affected account count
    """
    now = datetime.now(timezone.utc)
    heartbeat_cutoff = now - timedelta(days=settings.ZOMBIE_HEARTBEAT_DAYS)

    # Get all panchayats in the block
    panchayats = (
        db.query(GeoPanchayat)
        .filter(GeoPanchayat.block_name == block_name)
        .all()
    )
    panchayat_codes = [p.lgd_panchayat_code for p in panchayats]

    if not panchayat_codes:
        return {
            "block_name": block_name,
            "zombie_bcs": [],
            "total_affected_accounts": 0,
        }

    # Find zombie BCs
    all_bcs = (
        db.query(BCNode)
        .filter(BCNode.lgd_panchayat_code.in_(panchayat_codes))
        .all()
    )

    zombie_bcs = []
    for bc in all_bcs:
        is_zombie = False
        if bc.last_heartbeat_at is None:
            is_zombie = True
        else:
            last_hb = bc.last_heartbeat_at
            if last_hb.tzinfo is None:
                last_hb = last_hb.replace(tzinfo=timezone.utc)
            if last_hb < heartbeat_cutoff:
                is_zombie = True
        if bc.uptime_7d_pct < settings.ZOMBIE_UPTIME_THRESHOLD:
            is_zombie = True

        if is_zombie:
            zombie_bcs.append(bc)
            # Update status
            bc.status = "ZOMBIE_OFFLINE"

    if zombie_bcs:
        db.commit()

    # Count affected accounts (accounts in panchayats served only by zombie BCs)
    zombie_panchayat_codes = set(bc.lgd_panchayat_code for bc in zombie_bcs)
    affected_accounts = 0
    for code in zombie_panchayat_codes:
        # Check if there are any non-zombie BCs in that panchayat
        active_in_panchayat = any(
            bc.lgd_panchayat_code == code and bc not in zombie_bcs
            for bc in all_bcs
        )
        if not active_in_panchayat:
            count = (
                db.query(func.count(AccountToken.account_token_id))
                .filter(AccountToken.lgd_panchayat_code == code)
                .scalar()
            )
            affected_accounts += count or 0

    return {
        "block_name": block_name,
        "zombie_bcs": zombie_bcs,
        "total_affected_accounts": affected_accounts,
    }
