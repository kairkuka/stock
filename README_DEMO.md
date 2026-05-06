# AI Market Intelligence — Demo Walkthrough

This guide walks through the platform's key features using the pre-seeded demo dataset.
The demo includes 6 assets (BTC, ETH, BRENT, GOLD, SP500, NASDAQ), 90 days of price history,
forecasts, insights, market events, and a sample portfolio with active actions.

## Setup

```bash
# Backend
DEMO_MODE=true uvicorn app.main:app --reload

# Frontend
NEXT_PUBLIC_DEMO_MODE=true npm run dev --prefix frontend
```

When `DEMO_MODE=true` the server seeds demo data automatically on first startup.
A **DEMO** badge appears in the top bar to indicate you are viewing sample data.

---

## 7-Step Demo Flow

### 1. Dashboard

**URL:** `/dashboard`

- The **Market Overview** grid shows all 6 tracked assets with their latest prices, 7/30/90-day forecast pills, and change percentages.
- A **red high-priority actions banner** at the top surfaces urgent recommendations (e.g. "Reduce BTC — High Downside Risk").
- A **yellow insights banner** highlights active regime and signal warnings.
- Asset cards show inline badges: `Data` (low quality), `Insight` (active AI insight), `Action` (pending recommendation).
- The regime badge in the header shows the current market regime — the demo starts in **Risk-Off** after a transition from Risk-On.
- The "updated HH:MM" timestamp updates every time you hit **Refresh**.

---

### 2. BTC Asset Detail

**URL:** `/assets/BTC`

- **Overview tab** — 90-day price chart, current price, change %, and a data quality indicator.
- **Forecasts tab** — 7d (bearish, 38% prob, low confidence), 30d, and 90d forecasts with direction arrows and confidence bars.
- **Insights tab** — Two active insights: _High Downside Risk_ (high severity) and _Signal Conflict_ (medium severity) with driver details.
- **Events tab** — Recent market events including the Fed policy decision and BTC whale accumulation signal.
- **Actions tab** — Two pending actions: _Reduce BTC Position_ (high priority) and _Wait — Conflicting Signals_ (medium priority). Expand the rationale accordion to see the trigger details.
- **Data Quality card** (right panel) — freshness, completeness, and reliability scores for BTC price data.
- **Forecast Consensus card** — aggregated signal showing bearish lean with disagreement score.

---

### 3. Scenario Simulator

**URL:** `/scenario`

- Select **BTC** as the asset, set a horizon (e.g. 30 days), and apply a shock: e.g. **+20% price shock** or **volatility × 2**.
- The simulator runs a Monte Carlo overlay on the current forecast and returns a revised probability distribution.
- Compare the base-case forecast vs. the stressed scenario side by side.
- Try a **macro shock** (e.g. Fed rate +50bps) to see cross-asset spillover estimates.

---

### 4. AI Analyst

**URL:** `/analyst`

Suggested questions to demonstrate the AI analyst:

- *"Why is BTC flagged as high risk right now?"*
- *"What does the regime shift from risk-on to risk-off mean for my portfolio?"*
- *"Compare the 7-day forecasts for BTC and SP500."*
- *"What are the key drivers behind the SP500 strong conviction bullish signal?"*

The analyst responds with grounded reasoning based on current forecast data, regime context, and recent events — it does not make speculative investment recommendations.

---

### 5. Actions

**URL:** `/actions`

- The full action list shows 5 seeded actions across asset and portfolio scopes.
- Use the **filters** (asset symbol, type, priority) to narrow the view.
- The **priority count** badges in the header show 2 high-priority and 2 medium-priority actions at a glance.
- Click **▶ Rationale** on any card to expand the trigger details — shows confidence scores, disagreement metrics, and regime context that fired the rule.
- High-priority actions: _Reduce BTC Position_ and _Reduce — Regime Shift to Risk-Off_.
- Medium-priority actions: _Wait — Conflicting Signals_ (BTC) and _Review Portfolio Concentration_.
- Low-priority action: _Increase SP500 Allocation_ (strong conviction bullish).

---

### 6. Portfolio

**URL:** `/portfolio`

- The demo portfolio holds 4 positions: BTC (0.65 units), ETH (4.0), GOLD (2.0), SP500 (1.0).
- **Allocation chart** — BTC is intentionally overweight at ~40% to trigger the concentration review action.
- **Risk Drivers** panel — shows top contributing factors to portfolio volatility.
- **Recommended Actions card** — surfaces portfolio-scoped actions directly on this page with type badges and links to the full actions list.
- Click **Run Analysis** to trigger a live portfolio analysis (requires backend connection).

---

### 7. Reviews (Decision Journal)

**URL:** `/reviews` or `/journal`

- The Decision Journal shows 5 pre-seeded notes spanning the demo timeline:
  1. *Observation* — BTC whale accumulation detected
  2. *Hypothesis* — Fed pivot may be priced in
  3. *Decision* — Reduced BTC exposure by 10%
  4. *Observation* — Regime shift confirmed: risk-off
  5. *Review* — Position sizing in line with new regime targets

- The **Review Loop** (`/reviews`) overlays decision notes against actual price outcomes, letting you assess whether past hypotheses played out.
- This closes the feedback loop: forecast → action → decision → outcome review.

---

## Key Demo Talking Points

| Feature | What to show |
|---|---|
| Deterministic action engine | 5 rule-based triggers, no LLM hallucination, full rationale transparency |
| Regime awareness | Risk-on → Risk-off transition drives portfolio-level actions |
| Deduplication | Re-running analysis does not create duplicate actions (6-hour window) |
| Non-blocking UI | Dashboard loads instantly; insights/actions/regime arrive progressively |
| Data quality | BTC data quality card shows per-dimension scores; low-quality assets get a badge |
| Decision accountability | Journal + review loop ties forecasts to real decisions and outcomes |

---

## Resetting Demo Data

To re-seed from scratch, delete rows with `source = 'demo'` from the `prices` table and restart with `DEMO_MODE=true`. The seed script is idempotent and will not duplicate data.

```sql
DELETE FROM prices WHERE source = 'demo';
```

Then restart the backend — `seed_demo()` will run again on startup.
