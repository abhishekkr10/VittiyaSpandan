# Live Demo Guide

**Hosted prototype (synthetic data):** https://vittiyaspandan.vercel.app

The hosted demo runs entirely in the browser (`NEXT_PUBLIC_ENGINE=browser`) — no login, installation, or backend server is required. All data is stored locally in the browser session, so resetting or triggering scenarios never affects other viewers.

## Quick 90-second walkthrough

1. **LDM restoration view (`/ldm-dashboard`)**
   - Clean seed shows: **5 d** median restoration time (Kaplan–Meier, open cases censored), **5** open episodes, **4** open past deadline, **2** average failed attempts per episode.
2. **Inject a synthetic failure (Scenario Lab)**
   - Select Area: **Khorabar** → Service exception: **Authentication failure (AePS)** → **Run synthetic scenario**.
   - Rule **R1** flags **5** episodes (`open` rises from 5 to 10; median shifts from 5 d to 6 d).
3. **Inspect Owner queues (`/cbc-ops`)**
   - Open the **Episode queue** and inspect the plain-language reason, assigned owner, and SLA deadline.
   - Filter by owner: **Business Correspondent**, **Bank branch**, or **Scheme payment official**.
4. **Verify recovery (`/field-pwa` or episode card)**
   - Click **Simulate success & verify** on an open episode.
   - Closure requires a **matching success event** (same account, same service type, after the flag). The episode leaves the open list and `verified restored` increases from **13** to **14**.
5. **Try routing differences**
   - Run **Wage payment rejected (MGNREGA)** → routes to **Scheme payment official** (Rule R3).
   - Run **DBT credit exception (APBS)** → routes to **Bank branch**.
   - Re-running the same scenario skips accounts that already have an open episode (duplicate blocking).
6. **Reset demo**
   - Click **Reset demo** at the bottom of the page to restore the clean seed (`5 d · 5 · 4 · 2`).

## Scope reminder
All area names and accounts in the demo are illustrative synthetic data. There is **no** live connection to banks, NPCI, PFMS, or NREGASoft.
