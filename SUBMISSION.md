# Problem 2 – Illiquid Asset Valuation & Uncertainty Calibration
**Candidate Name:** [Full Name]
**Institution & Roll Identifier:** [College Name | Roll Number]
**GitHub Repository Link:** [URL]
**Target Commit Hash:** [SHA]

## 1. Problem Definition
An illiquid bond has no reliable quote. The engine must output a price with an interval whose coverage is provable, and refuse to price when evidence is thin.

## 2. Solution Approach with usecase
1. Analyst supplies a bond (rating, sector, tenor, liquidity, size, term sheet).
2. Engine builds the cash-flow schedule and prices off a bootstrapped benchmark curve.
3. It predicts the bond's z-spread, widens it to a 90% interval, and converts both to clean prices.
4. Output: `PRICED` (point, interval, three comparables) or `ABSTAIN` with a reason.

Trade-offs: modelling *spread over a curve* rather than price transfers across tenors and rate regimes. Ridge over boosted trees: determinism, auditability, minimal pinning; some accuracy cost.

## 3. User Interface Design (applicable: HTML report)
`results/report.html`: valuation cards (incl. an abstained out-of-distribution bond), coverage tables, calibration curve, abstain trade-offs.

## 4. System Architecture & Technical Approach
Target y = log z-spread (bps). Mean: ridge, λ by deterministic 5-fold CV. Scale σ(x): ridge on log|out-of-fold residual|. Conformal score s = |y−μ|/σ, calibrated per liquidity bucket (Mondrian) with the finite-sample quantile ⌈(n+1)(1−α)⌉/n; if that rank exceeds n the interval is infinite and the engine abstains. Price is strictly decreasing in spread, so spread-space coverage equals price-space coverage exactly (tested). Support gate: distance to the 5th nearest training bond versus the 99th percentile of leave-one-out distances.
Bond core: EOM-aware schedules, five day-counts, street-convention yield, brentq YTM, analytic duration/convexity.

## 5. Invariants, Concurrency & Edge Conditions
Invariants (28 tests, incl. Hypothesis properties):
- Float engine matches exact `Fraction` arithmetic to 1e-9; par bond prices to 100; YTM round-trips to 1e-9.
- Bootstrapped curve reprices its par instruments to 1 within 1e-12.
- ACT/ACT ISDA is additive over any date triple; schedules are monotone and end at maturity.
- Intervals nest across α; lo ≤ price ≤ hi always; calibration/train/test are a disjoint partition.
- No priced output ever exceeds the width policy or lies outside data support; looser policy never accepts fewer bonds.
- Same seed gives byte-identical `report.json`.

Adversarial cases: EOM maturities, last-day-of-February 30/360, 29-year CCC bond with INR 2 cr issue (refused), α too small for the calibration set (refused), covariate shift to illiquid bonds, nested output paths.

## 6. Empirical Benchmarks & Performance Metrics
Environment: seed 7, 8,000 synthetic bonds (4,000/2,000/2,000), Python 3.12.3, numpy 2.5.4, scipy 1.18.1, single core. Noise rises as liquidity falls, with Student-t(5) tails. **Results are on synthetic data and say nothing about real Yubi data.**

| 90% nominal | overall | illiquid bonds | illiquid/mid/liquid |
|---|---|---|---|
| Plain split conformal | 0.903 | **0.788** | 0.788 / 0.927 / 0.984 |
| Normalised only | 0.899 | 0.874 | 0.874 / 0.894 / 0.934 |
| Normalised + Mondrian (ours) | 0.895 | 0.885 | 0.885 / 0.904 / 0.891 |

At 95%: 0.952 overall, 0.954 illiquid. Across 25 unseen markets (n=3,000–12,500): 90% coverage 0.871–0.913, worst bucket 0.821; plain conformal on illiquid (seeds 21–25) 0.749–0.837. Price MAE 2.55 pts versus 3.41 for a rating×sector baseline. Abstain gate (4-pt width): 30% accepted, MAE 0.49 on accepted versus 3.45 on abstained, coverage on accepted 0.906. Latency per valuation over 25 runs: p50 156–184 µs; p99 203–1,337 µs (typical ≈250 µs; outliers are cold-start/scheduler jitter); batch 17,600–23,900 valuations/s (machine dependent).

## 7. Trade-Off Analysis & Scalability Limits
Mondrian buckets cost a little width. The guarantee assumes exchangeability within a bucket; regime change breaks it. Coverage *on accepted* bonds is empirical, not guaranteed, since abstention conditions on width.
At 10× scale: (a) brute-force kNN is O(n_train) per query: use an ANN index (HNSW); (b) the per-bond pricing loop bottlenecks batches: vectorise over padded cash-flow matrices; (c) drift: rolling or weighted recalibration with a score-distribution alarm.

## 8. AI Assistance Audit Log
Tool: Claude (Anthropic) for scaffolding, code, tests.
1. **Wrong expectation, caught by a test.** AI-written test asserted 33 days for 30/360 US from 28-Feb-2026 to 31-Mar-2026. The engine returned 30. Tracing showed the engine was right: the last-February rule sets d1=30, forcing d2 31→30. Test corrected.
2. **Marginal coverage hid a failure.** The initial plan used plain split conformal, which reports 0.903 overall. Per-bucket diagnostics exposed 0.788 on illiquid bonds, so the design moved to normalised Mondrian calibration; a test pins the contrast.
3. **Fragile output path.** AI-written `run.py` crashed on a nested `--out` directory (missing `parents=True`); found on unseen configurations, fixed, tested.
4. **Dead code.** A generated conditional expression (`... if False else ...`) was left in the pricing path; removed on review.
