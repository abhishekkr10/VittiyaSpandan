# Concept Summary & Governance Notes

This document summarizes the Round 1 proposal (**The India @ 71/100 Challenge · Theme 3**, Team Decepticon, `TM-8E26609D8AD`) alongside what is implemented in the synthetic prototype.

## Problem framing

India already has the core rails — PMJDY accounts, DBT/PFMS payments, AePS authentication, and Business Correspondents (BCs). What is missing is **ownership of recovery** across institutional boundaries:

- **Today:** bank, scheme, and BC each see only a fragment; the worker must locate the right office; a case can close administratively without money reaching the person.
- **Proposed:** open one linked service episode per failure, route to a named owner with a deadline, and close **only** on independently verified, service-matched recovery.

## Tiered prioritisation

- **Tier 1 (built in prototype — explainable rules):**
  - Repeated AePS failures (≥ 3 in 14 days) → Business Correspondent
  - Unresolved DBT / APBS exceptions (> 7 days) → Bank branch
  - Wage payment rejected / pending seeding (> 7 days) → Scheme payment official
  - Inactivity indicators (catalogued as review flags, not regulatory inoperation criteria)
- **Tier 2 (proposed — awaits Phase 0 labelled data):**
  - Separate Cox proportional hazards / Weibull survival models for access vs credit episodes to rank non-restoration risk within BC capacity caps.
  - Evaluated via future-held-out calibration, subgroup error, and precision at capacity vs Tier 1.

## Event contract & verification

Each event carries a bank-side keyed token, source event ID, episode ID, timestamp, channel/reason code, payment reference/type, owner, due date, action, and recovery evidence.

- Duplicate deliveries of the same source event are collapsed; distinct customer attempts are retained.
- Reversal is tracked **separately** from restored access.
- Restoration time is computed via **Kaplan–Meier** survival estimation with open cases censored at last observable follow-up.

## Regulatory fit & privacy

- **RBI TAT obligations (20 Sep 2019 circular):** listed AePS debit/confirmation or beneficiary-credit failures (T+5 adjustment); APBS delayed credit (T+1 reversal); INR 100/day compensation beyond applicable TAT where covered. Outreach thresholds never postpone statutory redress.
- **DPDP Act 2023:** purpose-limited to service recovery; bank stays data fiduciary; keyed tokens only (no Aadhaar numbers, biometrics, or names leave the bank boundary).
- **Primary KPIs:** Kaplan–Meier median restoration time by episode type, repeat visits per episode, worker travel time and lost workdays (via Phase 0 field diaries), 30/90-day voluntary usage, equity indicators (gender/age; caste consent-only for equity audit), and cost per verified restoration.
- **Provisional pilot target:** −20% median restoration time and repeat visits vs Phase 0 baseline (a target to revise after baseline, not an achieved result).
