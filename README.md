# VittiyaSpandan

**Vittiya (financial) + Spandan (pulse) — *From failed attempts to restored access.***

A privacy-first coordination, decision-support, and verification layer on top of existing banking rails — built for **The India @ 71/100 Challenge (Techfest IIT Bombay) · Theme 3: Financial Inclusion & Meaningful Banking Access**.

**Live prototype (synthetic data):** https://vittiyaspandan.vercel.app

| | |
|---|---|
| **Team** | Decepticon |
| **Team ID** | `TM-8E26609D8AD` |
| **Team Leader** | Abhishek Kumar Singh |
| **Institution** | Madan Mohan Malaviya University of Technology, Gorakhpur |

> **Honesty note:** This repository is a working **synthetic pilot prototype**. It is **not** connected to live banks, NPCI, PFMS, or DBT systems. No bank approval, partnership, or field outcome is claimed; thresholds, targets, and models await Phase 0 baseline validation.

---

## Why VittiyaSpandan?

India has built large-scale financial inclusion infrastructure (PMJDY, DBT/PFMS, AePS, and Business Correspondents), yet every system stops at its own boundary. When a rural wage credit or withdrawal fails:

- Bank, scheme, and BC each see only a fragment.
- The worker has to figure out which office to visit, often losing workdays.
- A case can be closed administratively without money actually reaching the person.

VittiyaSpandan reads approved failure signals, opens **one linked service episode per failure**, assigns a **named owner with a deadline** (BC, bank branch, or scheme payment official), and closes the episode **only on independently verified recovery** — a matching success event for the same account and service type, after the flag.

### Key Ground Evidence (dated snapshots)
- **Local MGNREGA MIS (R8.1.1 FTO Status, FY 2026–27, 1 Nov 2026):** Scheme-side wage rejections of **17 / 162 (~10.5%, 22 FTOs — small sample)** in Khorabar and **42 / 2,844 (~1.5%)** in Piprauli, Gorakhpur.
- **National scale:** **59.63 crore** PMJDY accounts (21 Oct 2026) and RBI FI-Index **70.0** (March 2026, released 16 Jul 2026).
- **Account use (Global Findex 2025):** **14%** of Indian adults (**16%** of account owners) had only inactive accounts; **18%** of women vs **11%** of men.
- **Authentication & awareness (LibTech 2020, 1,947 NREGA workers):** **40%** of CSP/BC users experienced a biometric failure in their last five transactions; **77%** with rejected payments did not know the rejection reason.
- **APBS eligibility snapshot (MoRD/PIB, 18 Mar 2025):** UP **8.23%** ineligible across all workers (**2.51%** among active workers); same-date all-worker comparators: Bihar **31.39%**, Jharkhand **38.61%**, Rajasthan **24.81%**.

---

## Architecture: Built vs Proposed

| Component | Status |
|---|---|
| Service Episode Engine (separate withdrawal & credit episodes) | Built in prototype (synthetic) |
| Tier 1 explainable rules (e.g., ≥3 failed AePS attempts in 14 days, DBT/APBS exceptions) | Built in prototype |
| Named owner routing (BC · bank branch · scheme official) with deadlines | Built in prototype |
| Service-matched verified recovery & audit-chain check | Built in prototype |
| LDM restoration dashboard, Kaplan–Meier curve, owner queues & field view | Built in prototype |
| Scenario Lab (inject synthetic failures and verify closure live) | Built in prototype |
| Live NREGASoft FTO / APBS / AePS / BC feed ingestion & deduplication | Proposed (needs approval) |
| Tier 2 survival-based risk ranking (Cox / Weibull) | Proposed (awaits Phase 0 data) |

---

## Repository Structure

```text
VittiyaSpandan/
├── backend/                  # FastAPI + SQLite pilot backend & tests
│   ├── app/
│   │   ├── main.py           # API entrypoint
│   │   ├── config.py         # Settings & configuration
│   │   ├── database.py       # SQLAlchemy session & setup
│   │   ├── models.py         # Database models
│   │   ├── schemas.py        # Pydantic schemas
│   │   ├── rules.py          # Tier 1 rules & owner routing
│   │   ├── kpis.py           # Restoration time & KPI calculations
│   │   └── engines/          # Analytical engines (excluded from live pilot path)
│   ├── tests/                # Core pipeline & v2 rules/KPI tests
│   ├── requirements-core.txt # Minimal runtime dependencies
│   └── Dockerfile
├── frontend/                 # Next.js 16 + React 19 + Tailwind + Recharts
│   ├── src/app/
│   │   ├── page.tsx          # Overview / landing
│   │   ├── ldm-dashboard/    # LDM restoration view & Kaplan–Meier curve
│   │   ├── cbc-ops/          # Owner queues & BC operations
│   │   └── field-pwa/        # Field interventions & verification flow
│   ├── src/components/       # Charts, Navbar, PilotWorkspace
│   ├── src/lib/              # API client, pilot types & browser engine
│   └── Dockerfile
└── docker-compose.yml
```

> The deployed Vercel frontend runs purely in-browser (`NEXT_PUBLIC_ENGINE=browser`) so judges can interact with the Scenario Lab without a live backend server.

---

## Run Locally

Python **3.11+** and Node.js **22** recommended.

### 1. Backend
```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-core.txt
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
API docs: `http://127.0.0.1:8000/docs`

### 2. Frontend
```powershell
cd frontend
npm ci
npm run dev -- --hostname 127.0.0.1
```
Open `http://localhost:3000` (`/ldm-dashboard`, `/cbc-ops`, `/field-pwa`).

### 3. Docker (optional)
```powershell
docker compose up --build
```

---

## Validation

### Backend tests
```powershell
cd backend
python -m unittest discover -s tests -v
```
Tests run against an isolated in-memory database and cover deduplication, service-matched evidence verification, chronology checks, invalid events, APBS channel rules, KPI computation, and idempotent closure.

### Frontend checks
```powershell
cd frontend
npm run lint
npm run build
```

---

## Privacy, Regulatory Fit & Roadmap

- **Privacy by design (DPDP Act 2023):** Purpose-limited to service recovery; bank stays data fiduciary. Analytics uses **keyed tokens only** — no Aadhaar numbers, biometrics, or names.
- **Statutory routes untouched:** RBI TAT redress (listed AePS debit/confirmation failures: T+5; APBS delayed credit: T+1; INR 100/day beyond TAT where applicable), CPGRAMS, and RBI Ombudsman remain immediately available and are never delayed by outreach thresholds.
- **Phased rollout (each with a go/no-go gate):**
  - **Phase 0 (Weeks 1–6):** LDM engagement, sponsor-bank approval, beneficiary/BC field diaries, root-cause & event mapping, baseline & funding validation.
  - **Phase 1 (Months 1–3):** Read-only shadow triage, false-positive calibration, limited assisted pilot (provisional targets: review in 24 h, assign in 48 h).
  - **Phase 2 (Months 4–6):** Outcome evaluation, Kaplan–Meier restoration analysis, cost per verified restoration, DLCC / SLBC review.
- **Provisional pilot target:** −20% median restoration time and repeat visits vs Phase 0 baseline (a pilot ambition, not an achieved result).
